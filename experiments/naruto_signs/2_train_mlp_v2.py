"""
Step 2 (v2): cross-person-robust Naruto hand sign trainer.

What changed vs 2_train_mlp.py (all on the existing raw 126-dim .npz files, no re-recording):
  1. Features v2 (naruto_features.to_rich_features_v2, 355 dims): adds per-hand joint bend
     angles, finger curl ratios, palm-normalised distances, bone directions and each hand in its
     own frame, so a hand looks the same whether or not the other hand was detected.
  2. Synthetic hand dropout: every 2-hand sample (and its augmented copies) is also turned into
     two 1-hand samples (keep left / keep right), re-normalised exactly like the live extractor.
     This teaches OX / TIGER / RAM / DOG what they look like when MediaPipe loses one hand.
  3. Geometry augmentation: mirror, global rotation/scale, small independent rotation per hand,
     landmark jitter; everything is re-normalised (mean-wrist origin, max-radius scale).
  4. Regularisation: L2 alpha=1e-2, early stopping, and an ensemble of MLPs (averaged log-probs).
  5. Honest evaluation: leave-one-person-out (GroupKFold over the 3 subjects). `--tune` runs a
     nested search (inner folds also leave a person out) so hyperparameters never see the test
     person. The softmax temperature is fitted on out-of-person predictions.
  6. Export: naruto_mlp_weights.npz (float16, feature_version=2, temperature) for the pure-NumPy
     NumpyMLP in naruto_features.py / gateway/pi5/hand_gesture.py. Old v1 weights are kept as
     naruto_mlp_weights_v1_backup.npz the first time you run this.

Usage (Mac, Python 3.8+, scikit-learn):
  python3 2_train_mlp_v2.py                # LOPO report + train + export (about 2-4 min)
  python3 2_train_mlp_v2.py --tune         # also nested GroupKFold search over alpha/hidden size
  python3 2_train_mlp_v2.py --skip-eval    # just train on all 3 people and export
"""

import argparse
import shutil
import time
import warnings
from pathlib import Path

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import confusion_matrix
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

from naruto_features import FEATURE_VERSION, NumpyMLP, to_rich_features_v2

warnings.filterwarnings("ignore", category=ConvergenceWarning)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
WEIGHTS_PATH = DATA_DIR / "naruto_mlp_weights.npz"
SIGN_NAMES = ["DRAGON", "TIGER", "DOG", "RAT", "RAM", "HORSE",
              "MONKEY", "BIRD", "OX", "SERPENT", "HARE", "BOAR"]

DEFAULTS = dict(hidden=(128, 64), alpha=1e-2, n_models=3)
AUG = dict(copies=3, rot=0.22, scale=0.10, jitter=0.015, per_hand=0.15)


# ============================================================ augmentation (raw 126-dim space)
def _split(X):
    return (X[:, :63].reshape(-1, 21, 3), X[:, 63:].reshape(-1, 21, 3),
            ~np.all(X[:, 63:] == 0, axis=1))


def _join(h1, h2, has2):
    h2 = h2.copy()
    h2[~has2] = 0
    return np.concatenate([h1.reshape(len(h1), -1), h2.reshape(len(h2), -1)], 1).astype(np.float32)


def _renorm(h1, h2, has2):
    """Same normalisation as extract_two_hand_features(): mean-wrist origin, max 2D radius scale."""
    origin = np.where(has2[:, None], (h1[:, 0] + h2[:, 0]) / 2, h1[:, 0])
    a, b = h1 - origin[:, None], h2 - origin[:, None]
    r = np.linalg.norm(a[..., :2], axis=2).max(1)
    rb = np.where(has2, np.linalg.norm(b[..., :2], axis=2).max(1), 0)
    s = np.maximum(np.maximum(r, rb), 1e-5)
    return a / s[:, None, None], b / s[:, None, None]


def mirror(X):
    h1, h2, has2 = _split(X)
    h1, h2 = h1.copy(), h2.copy()
    h1[..., 0] *= -1
    h2[..., 0] *= -1
    n1 = np.where(has2[:, None, None], h2, h1)  # left/right order flips after mirroring
    n2 = np.where(has2[:, None, None], h1, h2)
    return _join(n1, n2, has2)


def geom(X, rng, rot, scale, jitter, per_hand, **_):
    h1, h2, has2 = _split(X)
    n = len(X)
    ang = rng.uniform(-rot, rot, n)
    sc = rng.uniform(1 - scale, 1 + scale, n)
    c, s = np.cos(ang), np.sin(ang)
    M = np.stack([np.stack([c, -s], 1), np.stack([s, c], 1)], 1) * sc[:, None, None]
    out = []
    for h in (h1, h2):
        h = h.copy()
        xy = np.einsum("nij,nkj->nki", M, h[..., :2])
        if per_hand > 0:  # independent wrist-centred rotation per hand
            pa = rng.uniform(-per_hand, per_hand, n)
            pc, ps = np.cos(pa), np.sin(pa)
            P = np.stack([np.stack([pc, -ps], 1), np.stack([ps, pc], 1)], 1)
            w = xy[:, :1]
            xy = np.einsum("nij,nkj->nki", P, xy - w) + w
        h[..., :2] = xy + rng.normal(0, jitter, xy.shape)
        out.append(h)
    a, b = _renorm(out[0], out[1], has2)
    return _join(a, b, has2)


def drop_hand(X, y):
    """Each 2-hand sample -> two 1-hand samples (keep left, keep right), live-normalised."""
    h1, h2, has2 = _split(X)
    Xo, yo = [], []
    for keep in (h1[has2], h2[has2]):
        zeros, flag = np.zeros_like(keep), np.zeros(len(keep), bool)
        a, b = _renorm(keep, zeros, flag)
        Xo.append(_join(a, b, flag))
        yo.append(y[has2])
    return np.vstack(Xo), np.concatenate(yo)


def augment(X, y, rng, copies, **g):
    Xo, yo = [X, mirror(X)], [y, y]
    for _ in range(copies):
        Xo.append(geom(X, rng, **g))
        yo.append(y)
    base_X, base_y = np.vstack(Xo), np.concatenate(yo)
    Xd, yd = drop_hand(geom(base_X, rng, **g), base_y)
    return np.vstack([base_X, Xd]), np.concatenate([base_y, yd])


# ============================================================ model
def fit_ensemble(X_raw, y, hidden, alpha, n_models, seed=0):
    rng = np.random.default_rng(seed)
    Xa, ya = augment(X_raw, y, rng, **AUG)
    F = to_rich_features_v2(Xa)
    scaler = StandardScaler().fit(F)
    F = scaler.transform(F)
    members = []
    for k in range(n_models):
        m = MLPClassifier(hidden_layer_sizes=hidden, activation="relu", alpha=alpha,
                          max_iter=500, early_stopping=True, random_state=seed * 100 + k)
        members.append(m.fit(F, ya))
    return scaler, members


def ensemble_logprob(scaler, members, X_raw):
    F = scaler.transform(to_rich_features_v2(X_raw))
    lp = 0.0
    for m in members:
        lp = lp + np.log(np.clip(m.predict_proba(F), 1e-12, 1.0))
    return lp / len(members)


def fit_temperature(logp, y):
    """Pick T that minimises NLL of softmax(logp / T) on out-of-person predictions."""
    best_t, best_nll = 1.0, np.inf
    for t in np.linspace(0.5, 4.0, 36):
        z = logp / t
        z = z - z.max(1, keepdims=True)
        lp = z - np.log(np.exp(z).sum(1, keepdims=True))
        nll = -lp[np.arange(len(y)), y].mean()
        if nll < best_nll:
            best_t, best_nll = float(t), nll
    return best_t


def lopo(Xs, ys, hidden, alpha, n_models, report=True):
    """Leave-one-person-out == GroupKFold(n_splits=n_people) with groups = person id."""
    accs, all_lp, all_y = [], [], []
    for p in range(len(Xs)):
        Xtr = np.vstack([Xs[j] for j in range(len(Xs)) if j != p])
        ytr = np.concatenate([ys[j] for j in range(len(Xs)) if j != p])
        scaler, members = fit_ensemble(Xtr, ytr, hidden, alpha, n_models)
        lp = ensemble_logprob(scaler, members, Xs[p])
        pred = lp.argmax(1)
        acc = (pred == ys[p]).mean() * 100
        accs.append(acc)
        all_lp.append(lp)
        all_y.append(ys[p])
        if report:
            has2 = ~np.all(Xs[p][:, 63:] == 0, axis=1)
            print(f"  unseen person {p + 1}: {acc:6.2f}%   "
                  f"(2-hand frames {np.mean(pred[has2] == ys[p][has2]) * 100:5.1f}%, "
                  f"1-hand frames {np.mean(pred[~has2] == ys[p][~has2]) * 100:5.1f}%)", flush=True)
    return accs, np.vstack(all_lp), np.concatenate(all_y)


def nested_tune(Xs, ys):
    grid = [dict(hidden=h, alpha=a) for h in [(128, 64), (256, 128)] for a in (1e-3, 1e-2, 3e-2)]
    print("\n=== NESTED GROUP-K-FOLD TUNING (inner folds also leave one person out) ===")
    outer = []
    for p in range(len(Xs)):
        inner_idx = [j for j in range(len(Xs)) if j != p]
        scores = []
        for g in grid:
            accs, _, _ = lopo([Xs[j] for j in inner_idx], [ys[j] for j in inner_idx],
                              g["hidden"], g["alpha"], 1, report=False)
            scores.append(np.mean(accs))
        best = grid[int(np.argmax(scores))]
        scaler, members = fit_ensemble(np.vstack([Xs[j] for j in inner_idx]),
                                       np.concatenate([ys[j] for j in inner_idx]),
                                       best["hidden"], best["alpha"], DEFAULTS["n_models"])
        acc = (ensemble_logprob(scaler, members, Xs[p]).argmax(1) == ys[p]).mean() * 100
        outer.append(acc)
        print(f"  outer person {p + 1}: picked {best} -> {acc:.2f}%", flush=True)
    print(f"  --> Nested (unbiased) cross-person accuracy: {np.mean(outer):.2f}%")


# ============================================================ export
def export(scaler, members, temperature, classes, path):
    payload = {
        "mean": scaler.mean_.astype(np.float32),
        "scale": scaler.scale_.astype(np.float32),
        "classes": np.array(classes, dtype=np.int64),
        "rich_features": np.array(True),
        "feature_version": np.array(FEATURE_VERSION, dtype=np.int64),
        "temperature": np.array(temperature, dtype=np.float32),
        "n_layers": np.array(len(members[0].coefs_), dtype=np.int64),
        "n_models": np.array(len(members), dtype=np.int64),
    }
    for m_i, m in enumerate(members):
        for l_i, (W, b) in enumerate(zip(m.coefs_, m.intercepts_)):
            payload[f"W{m_i}_{l_i}"] = W.astype(np.float16)
            payload[f"b{m_i}_{l_i}"] = b.astype(np.float16)
    np.savez_compressed(path, **payload)


def main():
    ap = argparse.ArgumentParser(description="Train cross-person-robust Naruto sign MLP ensemble (v2)")
    ap.add_argument("--tune", action="store_true", help="nested GroupKFold hyperparameter search")
    ap.add_argument("--skip-eval", action="store_true", help="skip leave-one-person-out report")
    ap.add_argument("--n-models", type=int, default=DEFAULTS["n_models"])
    ap.add_argument("--alpha", type=float, default=DEFAULTS["alpha"])
    args = ap.parse_args()

    files = sorted(DATA_DIR.glob("naruto_landmarks_*.npz"))
    if not files:
        raise FileNotFoundError(f"No naruto_landmarks_*.npz in {DATA_DIR}")
    Xs, ys = [], []
    print("=== LOADING DATASETS (one file = one person) ===")
    for f in files:
        d = np.load(f)
        Xs.append(d["X"].astype(np.float32))
        ys.append(d["y"].astype(np.int64))
        has2 = ~np.all(Xs[-1][:, 63:] == 0, axis=1)
        print(f"  + {f.name}: {len(ys[-1])} samples, 2 hands visible in {has2.mean() * 100:.0f}% of frames")
    classes = sorted(set(np.concatenate(ys).tolist()))
    hidden = DEFAULTS["hidden"]
    temperature = 2.6  # value fitted by the full LOPO run; refitted below unless --skip-eval
    t0 = time.time()

    if not args.skip_eval and len(files) >= 2:
        print(f"\n=== LEAVE-ONE-PERSON-OUT (features v{FEATURE_VERSION}, {args.n_models}-MLP ensemble, "
              f"alpha={args.alpha}) ===")
        accs, lp, yy = lopo(Xs, ys, hidden, args.alpha, args.n_models)
        print(f"  --> Mean cross-person accuracy: {np.mean(accs):.2f}%")
        pred = lp.argmax(1)
        print("\n  Per-sign cross-person accuracy:")
        for c in classes:
            print(f"    {SIGN_NAMES[c]:8s} {np.mean(pred[yy == c] == c) * 100:6.1f}%")
        print("\n  Confusion matrix over all 3 held-out people (rows=true, cols=pred):")
        print("          " + " ".join(f"{SIGN_NAMES[c][:3]:>4}" for c in classes))
        for c, row in zip(classes, confusion_matrix(yy, pred, labels=classes)):
            print(f"    {SIGN_NAMES[c][:7]:7s} " + " ".join(f"{v:4d}" for v in row))
        temperature = fit_temperature(lp, yy)
        z = lp / temperature
        p = np.exp(z - z.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        ps = np.sort(p, 1)
        print(f"\n  Fitted softmax temperature on unseen-person predictions: T = {temperature:.2f}")
        print("  Live gating trade-off on unseen people (frame level, before smoothing):")
        for thr, marg in [(0.5, 0.0), (0.6, 0.2), (0.7, 0.3), (0.8, 0.4), (0.9, 0.6)]:
            keep = (ps[:, -1] >= thr) & (ps[:, -1] - ps[:, -2] >= marg)
            if keep.any():
                print(f"    p1>={thr:.1f} & p1-p2>={marg:.1f}: accepts {keep.mean() * 100:5.1f}% of frames, "
                      f"{np.mean(pred[keep] == yy[keep]) * 100:5.1f}% correct")

    if args.tune and len(files) >= 3:
        nested_tune(Xs, ys)

    print(f"\n=== FINAL MODEL: training {args.n_models} MLPs on all {len(files)} people ===")
    scaler, members = fit_ensemble(np.vstack(Xs), np.concatenate(ys), hidden, args.alpha, args.n_models)
    backup = DATA_DIR / "naruto_mlp_weights_v1_backup.npz"
    if WEIGHTS_PATH.exists() and not backup.exists():
        shutil.copy2(WEIGHTS_PATH, backup)
        print(f"  backed up previous weights -> {backup.name}")
    export(scaler, members, temperature, classes, WEIGHTS_PATH)

    # Sanity check: the pure-NumPy runtime reproduces sklearn, and timing per frame.
    rt = NumpyMLP(WEIGHTS_PATH)
    X_all = np.vstack(Xs)
    p_np = rt.predict_raw(X_all).argmax(1)
    p_sk = ensemble_logprob(scaler, members, X_all).argmax(1)
    t1 = time.perf_counter()
    for row in X_all[:300]:
        rt.predict_raw(row)
    ms = (time.perf_counter() - t1) / 300 * 1000
    print(f"  NumPy runtime agrees with sklearn on {np.mean(p_np == p_sk) * 100:.2f}% of samples")
    print(f"  {WEIGHTS_PATH.name}: {WEIGHTS_PATH.stat().st_size / 1024:.1f} KB, "
          f"{ms:.3f} ms/frame here (features + ensemble)")
    print(f"Done in {time.time() - t0:.0f}s. Copy naruto_mlp_weights.npz to gateway/pi5/.")


if __name__ == "__main__":
    main()
