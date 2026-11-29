"""
Dual-Mode MediaPipe Hand Recognizer for SCUTE Smart Locker:
  1) NARUTO MODE (default): 12 Naruto Hand Signs (2-hand MediaPipe + Rich 2D Features + pure-NumPy MLP)
     v2 model: 355-dim per-hand invariant features + MLP ensemble with temperature,
     EMA probability smoothing, confidence + margin gating & 0.25s occlusion grace period.
  2) PIN-4 BACKUP MODE: Original 0–9 One-Hand Finger Signature OTP.

Supports BOTH MediaPipe Tasks API (Pi 5 mediapipe 1.2.x) and legacy mp.solutions.hands.
"""

from collections import deque
import logging
import math
import time
import urllib.request
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_PATH = BASE_DIR / "hand_landmarker.task"
NARUTO_WEIGHTS_PATH = BASE_DIR / "naruto_mlp_weights.npz"

NARUTO_SIGNS: list[tuple[str, str]] = [
    ("DRAGON", "🐉"),
    ("TIGER", "🐯"),
    ("DOG", "🐶"),
    ("RAT", "🐭"),
    ("RAM", "🐏"),
    ("HORSE", "🐴"),
    ("MONKEY", "🐒"),
    ("BIRD", "🐦"),
    ("OX", "🐂"),
    ("SERPENT", "🐍"),
    ("HARE", "🐰"),
    ("BOAR", "🐗"),
]

DIGIT_MAP: dict[tuple[int, int, int, int, int], int] = {
    (0, 0, 0, 0, 0): 0,
    (0, 1, 0, 0, 0): 1,
    (0, 1, 1, 0, 0): 2,
    (0, 1, 1, 1, 0): 3,
    (0, 1, 1, 1, 1): 4,
    (1, 1, 1, 1, 1): 5,
    (1, 0, 0, 0, 0): 6,
    (1, 1, 0, 0, 0): 7,
    (1, 1, 1, 0, 0): 8,
    (1, 1, 1, 1, 0): 9,
}

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

# SCUTE Palette in OpenCV BGR
BGR_FLAME = (39, 125, 237)   # #ED7D27
BGR_WHITE = (247, 247, 247)  # #F7F7F7
BGR_INK = (20, 20, 20)       # #141414
BGR_GREEN = (90, 225, 90)


def _dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def classify_hand_0_to_9(lm) -> tuple[Optional[int], tuple[int, int, int, int, int]]:
    wrist = lm[0]
    index_mcp = lm[5]
    pinky_mcp = lm[17]

    thumb_up = int(
        _dist(lm[4], pinky_mcp) > _dist(lm[3], pinky_mcp) * 1.12
        and _dist(lm[4], index_mcp) > _dist(lm[3], index_mcp) * 1.05
    )

    finger_pairs = [(8, 6), (12, 10), (16, 14), (20, 18)]
    others = [
        int(_dist(lm[tip_i], wrist) > _dist(lm[pip_i], wrist) * 1.15)
        for tip_i, pip_i in finger_pairs
    ]

    sig = (thumb_up, others[0], others[1], others[2], others[3])
    return DIGIT_MAP.get(sig), sig


def extract_two_hand_raw(hand_landmarks_list) -> Optional[np.ndarray]:
    if not hand_landmarks_list:
        return None
    hands = sorted(hand_landmarks_list, key=lambda lm: lm[0].x)[:2]
    wrists = np.array([[h[0].x, h[0].y, h[0].z] for h in hands], dtype=np.float32)
    origin = wrists.mean(axis=0)
    all_pts = [
        np.array([[p.x, p.y, p.z] for p in h], dtype=np.float32) - origin
        for h in hands
    ]
    stacked = np.vstack(all_pts)
    scale = float(np.max(np.linalg.norm(stacked[:, :2], axis=1)))
    if scale < 1e-5:
        scale = 1.0
    feats = [(arr / scale).flatten() for arr in all_pts]
    if len(feats) == 1:
        feats.append(np.zeros(63, dtype=np.float32))
    return np.concatenate(feats).astype(np.float32)


# ---- Naruto features + pure-NumPy MLP ensemble (kept in sync with
# experiments/naruto_signs/naruto_features.py; supports old v1 and new v2 weights) ----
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


def draw_scute_skeletons(frame: np.ndarray, hands_list, badge_txt: str) -> None:
    if not hands_list:
        return
    h, w = frame.shape[:2]
    all_xs, all_ys = [], []
    for lm in hands_list:
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], BGR_FLAME, 3, cv2.LINE_AA)
        for idx, (x, y) in enumerate(pts):
            r = 6 if idx in (0, 4, 8, 12, 16, 20) else 4
            cv2.circle(frame, (x, y), r, BGR_WHITE, -1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), r, BGR_INK, 1, cv2.LINE_AA)
            all_xs.append(x)
            all_ys.append(y)

    x0 = max(6, min(all_xs) - 20)
    x1 = min(w - 6, max(all_xs) + 20)
    y0 = max(28, min(all_ys) - 20)
    y1 = min(h - 6, max(all_ys) + 18)
    c = 16
    for (cx, cy, dx, dy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
        cv2.line(frame, (cx + dx * c, cy), (cx, cy), BGR_FLAME, 2)
        cv2.line(frame, (cx, cy), (cx, cy + dy * c), BGR_FLAME, 2)

    bar_w = min(w - 6 - x0, max(195, len(badge_txt) * 11 + 16))
    cv2.rectangle(frame, (x0, y0 - 24), (x0 + bar_w, y0), BGR_FLAME, -1)
    cv2.putText(frame, badge_txt, (x0 + 6, y0 - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.52, BGR_INK, 2, cv2.LINE_AA)


class HandGestureRecognizer:
    def __init__(
        self,
        gesture_mode: str = "naruto",
        hold_confirm_sec: float = 0.9,
        inter_digit_cooldown_sec: float = 2.5,
    ) -> None:
        self.gesture_mode = gesture_mode if gesture_mode in ("naruto", "pin4") else "naruto"
        self.hold_confirm_sec = hold_confirm_sec
        self.inter_digit_cooldown_sec = inter_digit_cooldown_sec
        self.grace_sec = 0.25
        # Live gating (tuned on leave-one-person-out predictions, see 2_train_mlp_v2.py output):
        # accept a frame only if the smoothed top probability is high AND clearly ahead of #2.
        self.naruto_conf_threshold = 0.60
        self.naruto_margin_threshold = 0.25
        self.ema_alpha = 0.35  # weight of the newest frame (~5-frame memory at 15-30 FPS)

        self.available = False
        self._mp_mode: str = "none"
        self._landmarker = None
        self._mp = None
        self._naruto_mlp: Optional[NumpyMLP] = None

        # Hold-to-confirm + smoothing state
        self._candidate_id: Optional[int] = None
        self._candidate_since: float = 0.0
        self._last_seen_candidate: float = 0.0
        self._cooldown_until: float = 0.0
        self._ema_probs: Optional[np.ndarray] = None

        self._init_mediapipe()
        self._init_naruto_mlp()

    def set_mode(self, mode: str) -> None:
        if mode not in ("naruto", "pin4"):
            return
        if mode == "naruto" and self._naruto_mlp is None:
            logger.warning("Naruto MLP weights missing; keeping pin4 mode.")
            return
        if mode != self.gesture_mode:
            self.gesture_mode = mode
            self._candidate_id = None
            self._cooldown_until = 0.0
            self._ema_probs = None
            logger.info("Switched Pi 5 gesture mode -> %s", mode.upper())

    def _ensure_task_model(self) -> Path:
        if not MODEL_PATH.exists():
            logger.info("Downloading MediaPipe hand_landmarker.task (~7.5 MB)...")
            urllib.request.urlretrieve(MODEL_URL, str(MODEL_PATH))
            logger.info("Saved %s", MODEL_PATH)
        return MODEL_PATH

    def _init_naruto_mlp(self) -> None:
        if NARUTO_WEIGHTS_PATH.exists():
            try:
                self._naruto_mlp = NumpyMLP(NARUTO_WEIGHTS_PATH)
                logger.info(
                    "Loaded Naruto pure-NumPy MLP (%d signs) from %s",
                    len(self._naruto_mlp.classes_),
                    NARUTO_WEIGHTS_PATH.name,
                )
            except Exception as exc:
                logger.warning("Failed to load Naruto weights (%s); falling back to pin4.", exc)
                self.gesture_mode = "pin4"
        else:
            logger.warning("Naruto weights not found at %s; using pin4 mode.", NARUTO_WEIGHTS_PATH)
            self.gesture_mode = "pin4"

    def _init_mediapipe(self) -> None:
        try:
            import mediapipe as mp

            self._mp = mp
            if hasattr(mp, "tasks") and hasattr(mp.tasks, "vision"):
                model_file = self._ensure_task_model()
                options = mp.tasks.vision.HandLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(model_file)),
                    running_mode=mp.tasks.vision.RunningMode.IMAGE,
                    num_hands=2,
                    min_hand_detection_confidence=0.5,
                    min_hand_presence_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                self._landmarker = mp.tasks.vision.HandLandmarker.create_from_options(options)
                self._mp_mode = "tasks"
                self.available = True
                logger.info("MediaPipe Tasks HandLandmarker initialized (2-hand dual-mode)")
                return

            if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
                self._landmarker = mp.solutions.hands.Hands(
                    static_image_mode=False,
                    max_num_hands=2,
                    min_detection_confidence=0.5,
                    min_tracking_confidence=0.5,
                )
                self._mp_mode = "legacy"
                self.available = True
                logger.info("MediaPipe Legacy Hands initialized (2-hand dual-mode)")
        except Exception as exc:
            logger.warning("MediaPipe init failed (%s); hand gesture OTP disabled.", exc)
            self.available = False

    def _detect_hands(self, frame_bgr: np.ndarray):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self._mp_mode == "tasks":
            mp_img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            res = self._landmarker.detect(mp_img)
            return res.hand_landmarks or []
        if self._mp_mode == "legacy":
            res = self._landmarker.process(rgb)
            if res.multi_hand_landmarks:
                return [h.landmark for h in res.multi_hand_landmarks]
            return []
        return []

    def process(self, frame_bgr: np.ndarray, annotated_bgr: Optional[np.ndarray] = None) -> dict:
        out = {
            "mode": self.gesture_mode,
            "confirmed_digit": None,
            "confirmed_sign": None,
            "confirmed_emoji": None,
            "confirmed_sign_index": None,
            "confidence": 0.0,
            "fingers": [],
            "hands_count": 0,
        }
        if not self.available or self._landmarker is None:
            return out

        hands = self._detect_hands(frame_bgr)
        out["hands_count"] = len(hands)
        now = time.time()

        pred_id: Optional[int] = None
        conf: float = 0.0
        fingers: list[int] = []
        badge_txt = "NARUTO JUTSU" if self.gesture_mode == "naruto" else "SCUTE PIN-4"

        if self.gesture_mode == "naruto" and self._naruto_mlp is not None:
            raw_feat = extract_two_hand_raw(hands)
            if raw_feat is not None:
                probs = self._naruto_mlp.predict_raw(raw_feat)[0]
                # EMA smoothing: reacts faster than a 5-frame mean but still kills 1-frame flicker
                if self._ema_probs is None:
                    self._ema_probs = probs
                else:
                    self._ema_probs = self.ema_alpha * probs + (1.0 - self.ema_alpha) * self._ema_probs
                avg_probs = self._ema_probs
                order = np.argsort(avg_probs)[::-1]
                best_pos = int(order[0])
                conf = float(avg_probs[best_pos])
                margin = conf - float(avg_probs[order[1]])
                best_cls = int(self._naruto_mlp.classes_[best_pos])
                if conf >= self.naruto_conf_threshold and margin >= self.naruto_margin_threshold:
                    pred_id = best_cls
                    badge_txt = f"JUTSU: {NARUTO_SIGNS[best_cls][0]} {int(conf * 100)}%"
                else:
                    badge_txt = f"SCANNING ({NARUTO_SIGNS[best_cls][0]} {int(conf * 100)}%)"
            else:
                self._ema_probs = None
        else:
            # Backup PIN-4 mode (one-hand 0-9)
            if hands:
                digit, sig = classify_hand_0_to_9(hands[0])
                fingers = list(sig)
                pred_id = digit
                conf = 1.0 if digit is not None else 0.0
                badge_txt = f"PIN-4 / DIGIT {digit}" if digit is not None else "PIN-4 HAND"

        out["confidence"] = round(conf, 3)
        out["fingers"] = fingers

        if annotated_bgr is not None and hands:
            draw_scute_skeletons(
                annotated_bgr,
                hands if self.gesture_mode == "naruto" else [hands[0]],
                badge_txt,
            )

        # Hold-to-confirm state machine with cooldown & grace period
        progress = 0.0
        if now < self._cooldown_until:
            self._candidate_id = None
            rem = self._cooldown_until - now
            if annotated_bgr is not None:
                h, w = annotated_bgr.shape[:2]
                cv2.rectangle(annotated_bgr, (14, h - 52), (320, h - 14), BGR_INK, -1)
                cv2.putText(
                    annotated_bgr,
                    f"NEXT IN {rem:.1f}s",
                    (24, h - 26),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.68,
                    BGR_GREEN,
                    2,
                    cv2.LINE_AA,
                )
            return out

        if pred_id is not None:
            if pred_id != self._candidate_id:
                self._candidate_id = pred_id
                self._candidate_since = now
            self._last_seen_candidate = now
            progress = min(1.0, (now - self._candidate_since) / self.hold_confirm_sec)

            if progress >= 1.0:
                if self.gesture_mode == "naruto":
                    sign_name, emoji = NARUTO_SIGNS[pred_id]
                    out["confirmed_sign"] = sign_name
                    out["confirmed_emoji"] = emoji
                    out["confirmed_sign_index"] = pred_id
                else:
                    out["confirmed_digit"] = pred_id
                self._cooldown_until = now + self.inter_digit_cooldown_sec
                self._candidate_id = None
                self._ema_probs = None
        elif self._candidate_id is not None:
            if (now - self._last_seen_candidate) > self.grace_sec:
                self._candidate_id = None
            else:
                progress = min(1.0, (self._last_seen_candidate - self._candidate_since) / self.hold_confirm_sec)

        # Draw bottom hold progress bar on preview
        if annotated_bgr is not None and self._candidate_id is not None:
            h, w = annotated_bgr.shape[:2]
            lbl = (
                f"HOLD {NARUTO_SIGNS[self._candidate_id][0]} ({int(progress * 100)}%)"
                if self.gesture_mode == "naruto"
                else f"HOLD DIGIT {self._candidate_id} ({int(progress * 100)}%)"
            )
            cv2.rectangle(annotated_bgr, (14, h - 60), (350, h - 12), BGR_INK, -1)
            cv2.putText(annotated_bgr, lbl, (24, h - 35), cv2.FONT_HERSHEY_SIMPLEX, 0.62, BGR_WHITE, 2, cv2.LINE_AA)
            cv2.rectangle(annotated_bgr, (24, h - 24), (24 + int(310 * progress), h - 16), BGR_FLAME, -1)

        return out

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
