"""
Pure-NumPy feature extraction + inference for the 12-class Naruto hand sign model (v2).

Zero dependencies besides NumPy, so this exact file runs on the Mac (training) and on the
Raspberry Pi 5 (inference). Copy it next to gateway/pi5/hand_gesture.py, or import the pieces.

Input: the raw 126-dim vector produced by extract_two_hand_features() / extract_two_hand_raw()
  [hand1 21x(x,y,z) | hand2 21x(x,y,z)], hands sorted left-to-right by wrist x, centred at the
  mean wrist, scaled by the max 2D radius; hand2 is all zeros when only one hand was detected.

Feature version 2 (FEATURE_DIM = 355), per sample:
  - 2D (x, y) of both hands in the shared frame                         84
  - per hand (x2, zeroed for a missing hand2):                    117 x 2 = 234
      15 joint bend cosines, 5 finger curl ratios, 5 tip-wrist and 10 tip-tip
      distances normalised by palm size, 20 bone unit directions (40), 21 points in
      the hand's own frame (wrist origin, palm-length scale) (42)
  - cross-hand distances between wrist + 5 tips of each hand (6x6)      36
  - has_second_hand flag                                                  1
"""

from pathlib import Path

import numpy as np

FEATURE_VERSION = 2
TIPS = np.array([4, 8, 12, 16, 20])
_CHAINS = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [0, 9, 10, 11, 12], [0, 13, 14, 15, 16], [0, 17, 18, 19, 20]]
_TRI = np.array([(c[i], c[i + 1], c[i + 2]) for c in _CHAINS for i in range(3)])  # 15 joints
_BONES = np.array([(c[i], c[i + 1]) for c in _CHAINS for i in range(4)])  # 20 bones
_TT_I, _TT_J = np.triu_indices(5, 1)
_KP = np.r_[0, TIPS]
_CR_I, _CR_J = [a.ravel() for a in np.meshgrid(_KP, _KP)]


def _dist(a, b):
    return np.sqrt(((a - b) ** 2).sum(-1))


def _hand_feats(h):
    """h: (n, 21, 2) -> (n, 117) scale/translation-invariant features of one hand."""
    n = len(h)
    w = h[:, 0]
    palm = np.maximum(_dist(h[:, 9], w), 1e-4)[:, None]
    a = h[:, _TRI[:, 0]] - h[:, _TRI[:, 1]]
    b = h[:, _TRI[:, 2]] - h[:, _TRI[:, 1]]
    cos = (a * b).sum(-1) / (np.sqrt((a * a).sum(-1) * (b * b).sum(-1)) + 1e-6)
    bone_v = h[:, _BONES[:, 1]] - h[:, _BONES[:, 0]]
    bone_l = np.sqrt((bone_v ** 2).sum(-1))
    finger_len = bone_l.reshape(n, 5, 4).sum(-1)
    tip_w = _dist(h[:, TIPS], w[:, None])
    return np.concatenate([
        cos,                                                    # 15
        tip_w / (finger_len + 1e-6),                            # 5  curl ratio (1 = straight)
        tip_w / palm,                                           # 5
        _dist(h[:, TIPS[_TT_I]], h[:, TIPS[_TT_J]]) / palm,     # 10
        (bone_v / (bone_l[..., None] + 1e-6)).reshape(n, -1),   # 40
        ((h - w[:, None]) / palm[:, None]).reshape(n, -1),      # 42
    ], 1)


def to_rich_features_v2(X: np.ndarray) -> np.ndarray:
    """Raw (126,) or (N, 126) -> (355,) or (N, 355) float32."""
    X = np.asarray(X, dtype=np.float32)
    single = X.ndim == 1
    X = X.reshape(1, -1) if single else X
    n = len(X)
    a = X[:, :63].reshape(n, 21, 3)[..., :2]
    b = X[:, 63:].reshape(n, 21, 3)[..., :2]
    m = (~np.all(X[:, 63:] == 0, axis=1))[:, None].astype(np.float32)
    out = np.concatenate([
        a.reshape(n, -1), b.reshape(n, -1) * m,
        _hand_feats(a), _hand_feats(b) * m,
        _dist(a[:, _CR_I], b[:, _CR_J]) * m,
        m,
    ], 1).astype(np.float32)
    return out[0] if single else out


FEATURE_DIM = 84 + 2 * 117 + 36 + 1


def to_rich_features_v1(X: np.ndarray) -> np.ndarray:
    """Original 120-dim features (kept so old naruto_mlp_weights.npz files still work)."""
    X = np.asarray(X, dtype=np.float32)
    single = X.ndim == 1
    X = X.reshape(1, -1) if single else X
    n = len(X)
    a = X[:, :63].reshape(n, 21, 3)[..., :2]
    b = X[:, 63:].reshape(n, 21, 3)[..., :2]
    m = (~np.all(X[:, 63:] == 0, axis=1))[:, None].astype(np.float32)

    def dd(h):
        return np.concatenate([_dist(h[:, TIPS], h[:, :1]), _dist(h[:, TIPS[_TT_I]], h[:, TIPS[_TT_J]])], 1)

    out = np.concatenate([a.reshape(n, -1), b.reshape(n, -1), dd(a), dd(b) * m,
                          _dist(a[:, TIPS], b[:, TIPS]) * m, m], 1).astype(np.float32)
    return out[0] if single else out


class NumpyMLP:
    """
    Pure-NumPy inference for one MLP or an averaged ensemble of MLPs.

    Reads both formats:
      - old single model:  mean, scale, classes, n_layers, W0.., b0..          (feature v1)
      - new ensemble:      + n_models, feature_version, temperature, and
                           W{m}_{i} / b{m}_{i} per member (float16 on disk)
    `featurize(raw126)` picks the right feature function automatically.
    """

    def __init__(self, weights_path) -> None:
        d = np.load(Path(weights_path))
        self.mean = d["mean"].astype(np.float32)
        self.scale = d["scale"].astype(np.float32)
        self.classes_ = d["classes"].astype(np.int64)
        self.rich_features = bool(d["rich_features"]) if "rich_features" in d else True
        self.feature_version = int(d["feature_version"]) if "feature_version" in d else 1
        self.temperature = float(d["temperature"]) if "temperature" in d else 1.0
        n_layers = int(d["n_layers"])
        if "n_models" in d:
            self.members = [
                ([d[f"W{m}_{i}"].astype(np.float32) for i in range(n_layers)],
                 [d[f"b{m}_{i}"].astype(np.float32) for i in range(n_layers)])
                for m in range(int(d["n_models"]))
            ]
        else:
            self.members = [([d[f"W{i}"].astype(np.float32) for i in range(n_layers)],
                             [d[f"b{i}"].astype(np.float32) for i in range(n_layers)])]

    def featurize(self, raw: np.ndarray) -> np.ndarray:
        if not self.rich_features:
            return np.asarray(raw, dtype=np.float32)
        return to_rich_features_v2(raw) if self.feature_version >= 2 else to_rich_features_v1(raw)

    def logits(self, x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(x).astype(np.float32)
        a0 = (x - self.mean) / self.scale
        total = 0.0
        for coefs, bias in self.members:
            a = a0
            for i in range(len(coefs) - 1):
                a = np.maximum(0.0, a @ coefs[i] + bias[i])
            z = a @ coefs[-1] + bias[-1]
            z = z - z.max(-1, keepdims=True)
            total = total + (z - np.log(np.exp(z).sum(-1, keepdims=True)))  # log-softmax
        return total / len(self.members)

    def predict_proba(self, x: np.ndarray, temperature=None) -> np.ndarray:
        t = self.temperature if temperature is None else temperature
        z = self.logits(x) / max(t, 1e-3)
        z = z - z.max(-1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(-1, keepdims=True)

    def predict_raw(self, raw126: np.ndarray) -> np.ndarray:
        """Convenience: raw 126-dim landmarks -> class probabilities."""
        return self.predict_proba(self.featurize(raw126))
