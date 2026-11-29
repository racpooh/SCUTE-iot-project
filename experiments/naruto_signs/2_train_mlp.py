"""
Step 2: Train Augmented Rich-Feature MLP Classifier on collected 2-hand MediaPipe landmarks.
Automatically merges all data/naruto_landmarks*.npz files (e.g. 01, 02, 03...).
Usage:
  python3 2_train_mlp.py          # Train all 12 signs
  python3 2_train_mlp.py --top8   # Train the 8 cleanest signs (drops occluded OX/TIGER/RAM/DOG)
"""

import argparse
import joblib
import numpy as np
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import DATA_DIR, MLP_MODEL_PATH, SIGNS, WEIGHTS_PATH, to_rich_features

# Top 8 signs with highest 2-hand visibility & cross-person accuracy (~90%)
TOP8_INDICES = [0, 3, 5, 6, 7, 9, 10, 11]  # DRAGON, RAT, HORSE, MONKEY, BIRD, SERPENT, HARE, BOAR


def augment_raw(X: np.ndarray, y: np.ndarray, copies: int = 3, seed: int = 42):
    """Mirror + random 2D rotation (+/-12.5 deg) + scale (+/-10%) + landmark jitter."""
    rng = np.random.default_rng(seed)
    X_out, y_out = [X], [y]

    # 1. Horizontal mirror (flip X, re-sort hands left-to-right)
    Xm = X.copy()
    for i in range(len(Xm)):
        h1 = Xm[i, :63].reshape(21, 3)
        h2 = Xm[i, 63:].reshape(21, 3)
        h1[:, 0] *= -1.0
        if not np.all(h2 == 0):
            h2[:, 0] *= -1.0
            if h2[0, 0] < h1[0, 0]:
                Xm[i, :63] = h2.flatten()
                Xm[i, 63:] = h1.flatten()
            else:
                Xm[i, :63] = h1.flatten()
                Xm[i, 63:] = h2.flatten()
        else:
            Xm[i, :63] = h1.flatten()
    X_out.append(Xm)
    y_out.append(y)

    # 2. Rotation + scale + Gaussian jitter copies
    for _ in range(copies):
        Xa = X.copy()
        angles = rng.uniform(-0.22, 0.22, size=len(X))
        scales = rng.uniform(0.90, 1.10, size=len(X))
        for i in range(len(Xa)):
            c, s = np.cos(angles[i]), np.sin(angles[i])
            sc = scales[i]
            for off in (0, 63):
                pts = Xa[i, off : off + 63].reshape(21, 3)
                if np.all(pts == 0):
                    continue
                x0, y0 = pts[:, 0].copy(), pts[:, 1].copy()
                pts[:, 0] = (c * x0 - s * y0) * sc + rng.normal(0.0, 0.015, 21)
                pts[:, 1] = (s * x0 + c * y0) * sc + rng.normal(0.0, 0.015, 21)
                Xa[i, off : off + 63] = pts.flatten()
        X_out.append(Xa)
        y_out.append(y)

    return np.vstack(X_out), np.concatenate(y_out)


def build_model():
    return make_pipeline(
        StandardScaler(),
        MLPClassifier(
            hidden_layer_sizes=(128, 64),
            activation="relu",
            max_iter=500,
            early_stopping=True,
            random_state=42,
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Naruto Hand Signs MLP")
    parser.add_argument(
        "--top8",
        action="store_true",
        help="Train only the 8 cleanest signs (DRAGON, RAT, HORSE, MONKEY, BIRD, SERPENT, HARE, BOAR)",
    )
    args = parser.parse_args()

    files = sorted(DATA_DIR.glob("naruto_landmarks*.npz"))
    if not files:
        raise FileNotFoundError(
            f"No dataset files found in {DATA_DIR}. Run 1_collect_data.py 01 first."
        )

    X_parts, y_parts, set_names = [], [], []
    print("=== LOADING DATASETS ===")
    for f in files:
        d = np.load(f)
        Xf, yf = d["X"], d["y"]
        if args.top8:
            mask = np.isin(yf, TOP8_INDICES)
            Xf, yf = Xf[mask], yf[mask]
        X_parts.append(Xf)
        y_parts.append(yf)
        set_names.append(f.stem)
        print(f"  + {f.name}: {len(yf)} samples")

    X = np.vstack(X_parts)
    y = np.concatenate(y_parts)
    unique_classes = sorted(set(int(v) for v in y))
    names = [SIGNS[i][0] for i in unique_classes]
    mode_label = "TOP-8 SIGNS" if args.top8 else f"ALL {len(unique_classes)} SIGNS"
    print(f"Mode: {mode_label} | Total merged: {len(y)} raw samples.\n")

    # Cross-person check when >= 2 sets exist
    if len(files) >= 2:
        print("=== CROSS-SET GENERALIZATION (Rich 2D + Augmentation) ===")
        accs = []
        for i in range(len(files)):
            X_tr_raw = np.vstack([X_parts[j] for j in range(len(files)) if j != i])
            y_tr_raw = np.concatenate([y_parts[j] for j in range(len(files)) if j != i])
            X_te_raw, y_te = X_parts[i], y_parts[i]

            X_tr_aug, y_tr_aug = augment_raw(X_tr_raw, y_tr_raw, copies=3)
            m = build_model()
            m.fit(to_rich_features(X_tr_aug), y_tr_aug)
            acc_cross = accuracy_score(y_te, m.predict(to_rich_features(X_te_raw))) * 100.0
            accs.append(acc_cross)
            print(f"  Test on {set_names[i]} (unseen person): {acc_cross:.2f}%")
        print(f"  --> Mean Cross-Person Accuracy: {np.mean(accs):.2f}%\n")

    # Combined 80/20 evaluation (augment ONLY training split to avoid leakage)
    X_train_raw, X_test_raw, y_train_raw, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    X_train_aug, y_train_aug = augment_raw(X_train_raw, y_train_raw, copies=3)
    model = build_model()
    model.fit(to_rich_features(X_train_aug), y_train_aug)

    preds = model.predict(to_rich_features(X_test_raw))
    acc = accuracy_score(y_test, preds) * 100.0

    print(f"================ NARUTO MLP EVALUATION ({mode_label}) ================")
    print(f"Test Samples : {len(y_test)} / Raw Total {len(y)}")
    print(f"Test Accuracy: {acc:.2f}%\n")
    print(classification_report(y_test, preds, labels=unique_classes, target_names=names, digits=3))
    print("Confusion Matrix (rows=true, cols=pred):")
    print(confusion_matrix(y_test, preds, labels=unique_classes))
    print("======================================================================\n")

    # Retrain on 100% of augmented data for live inference
    X_full_aug, y_full_aug = augment_raw(X, y, copies=4)
    final_model = build_model()
    final_model.fit(to_rich_features(X_full_aug), y_full_aug)
    joblib.dump(
        {
            "model": final_model,
            "classes": unique_classes,
            "sets": set_names,
            "rich_features": True,
        },
        MLP_MODEL_PATH,
    )

    # Also export portable pure-NumPy weights (zero sklearn needed on Raspberry Pi 5!)
    scaler = final_model.named_steps["standardscaler"]
    mlp = final_model.named_steps["mlpclassifier"]
    payload = {
        "mean": scaler.mean_.astype(np.float32),
        "scale": scaler.scale_.astype(np.float32),
        "classes": np.array(mlp.classes_, dtype=np.int64),
        "rich_features": np.array(True),
        "n_layers": np.array(len(mlp.coefs_), dtype=np.int64),
    }
    for idx, (w_mat, b_vec) in enumerate(zip(mlp.coefs_, mlp.intercepts_)):
        payload[f"W{idx}"] = w_mat.astype(np.float32)
        payload[f"b{idx}"] = b_vec.astype(np.float32)
    np.savez_compressed(WEIGHTS_PATH, **payload)

    print(
        f"Saved final MLP model ({mode_label}, trained on {len(y_full_aug)} augmented samples) to:\n"
        f"  - {MLP_MODEL_PATH}\n"
        f"  - {WEIGHTS_PATH} (portable NumPy weights for Pi 5)"
    )


if __name__ == "__main__":
    main()
