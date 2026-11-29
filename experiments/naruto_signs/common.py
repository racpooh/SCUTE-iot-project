"""
Shared 2-Hand MediaPipe HandLandmarker + Feature Extraction for 12 Naruto Hand Signs.
Completely isolated from the production SCUTE 4-digit OTP system.
"""

import urllib.request
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

# Exact 3x4 chart order (left-to-right, top-to-bottom): (name, emoji, keyboard_key)
SIGNS = [
    ("DRAGON", "🐉", "1"),
    ("TIGER", "🐯", "2"),
    ("DOG", "🐶", "3"),
    ("RAT", "🐭", "4"),
    ("RAM", "🐏", "5"),
    ("HORSE", "🐴", "6"),
    ("MONKEY", "🐒", "7"),
    ("BIRD", "🐦", "8"),
    ("OX", "🐂", "9"),
    ("SERPENT", "🐍", "0"),
    ("HARE", "🐰", "-"),
    ("BOAR", "🐗", "="),
]

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
TASK_MODEL_PATH = DATA_DIR / "hand_landmarker.task"
DATASET_PATH = DATA_DIR / "naruto_landmarks.npz"
MLP_MODEL_PATH = DATA_DIR / "naruto_mlp.joblib"
WEIGHTS_PATH = DATA_DIR / "naruto_mlp_weights.npz"

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

BGR_FLAME = (39, 125, 237)
BGR_WHITE = (247, 247, 247)
BGR_INK = (20, 20, 20)


class TwoHandDetector:
    """Unified 2-hand MediaPipe detector supporting BOTH legacy mp.solutions (Mac 0.8.x) and Tasks API (Pi 5 1.x)."""

    def __init__(self) -> None:
        import mediapipe as mp

        self.mp = mp
        self.mode = "none"
        self._detector = None

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
            self._detector = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self.mode = "legacy"
            print("[MediaPipe] Using mp.solutions.hands (2-hand mode)")
        elif hasattr(mp, "tasks") and hasattr(mp.tasks, "vision"):
            if not TASK_MODEL_PATH.exists():
                print(f"Downloading MediaPipe hand_landmarker.task to {TASK_MODEL_PATH}...")
                urllib.request.urlretrieve(MODEL_URL, str(TASK_MODEL_PATH))
            options = mp.tasks.vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(TASK_MODEL_PATH)),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                num_hands=2,
                min_hand_detection_confidence=0.5,
                min_hand_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._detector = mp.tasks.vision.HandLandmarker.create_from_options(options)
            self.mode = "tasks"
            print("[MediaPipe] Using Tasks HandLandmarker (2-hand mode)")
        else:
            raise RuntimeError("Unsupported mediapipe version installed.")

    def detect(self, frame_bgr: np.ndarray):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        if self.mode == "legacy":
            res = self._detector.process(rgb)
            if res.multi_hand_landmarks:
                return [h.landmark for h in res.multi_hand_landmarks]
            return []
        mp_img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        res = self._detector.detect(mp_img)
        return res.hand_landmarks or []

    def close(self) -> None:
        if self._detector is not None:
            self._detector.close()


def extract_two_hand_features(hand_landmarks_list) -> Optional[np.ndarray]:
    """
    Converts 1 or 2 MediaPipe hands into a translation- and scale-invariant 126-dim vector:
      - Sort detected hands left-to-right by wrist X so hand order is deterministic.
      - Center all coordinates around the mean wrist position.
      - Scale by max distance from center so distance from camera doesn't affect accuracy.
      - Pad with zeros if only 1 hand is momentarily visible.
    """
    if not hand_landmarks_list:
        return None

    # Sort left-to-right by wrist x
    hands = sorted(hand_landmarks_list, key=lambda lm: lm[0].x)[:2]

    wrists = np.array([[h[0].x, h[0].y, h[0].z] for h in hands], dtype=np.float32)
    origin = wrists.mean(axis=0)

    all_pts = []
    for h in hands:
        arr = np.array([[p.x, p.y, p.z] for p in h], dtype=np.float32) - origin
        all_pts.append(arr)

    stacked = np.vstack(all_pts)
    scale = float(np.max(np.linalg.norm(stacked[:, :2], axis=1)))
    if scale < 1e-5:
        scale = 1.0

    feats = []
    for arr in all_pts:
        feats.append((arr / scale).flatten())  # 63 floats per hand

    if len(feats) == 1:
        feats.append(np.zeros(63, dtype=np.float32))

    return np.concatenate(feats).astype(np.float32)  # 126 floats total


def to_rich_features(X: np.ndarray) -> np.ndarray:
    """
    Convert raw 126-dim (x,y,z) 2-hand vectors into a 120-dim noise-resistant feature vector:
      - Drops noisy MediaPipe Z depth (unstable when hands overlap)
      - Keeps normalized 2D (x,y) for both hands (84 floats)
      - Adds fingertip-to-wrist & fingertip-to-fingertip distances per hand (15 + 15 = 30 floats)
      - Adds cross-hand fingertip distances (5 floats) + 2-hand visibility flag (1 float)
    Works on either a single 1D vector (126,) or a 2D batch (N, 126).
    """
    single = X.ndim == 1
    arr = X.reshape(1, -1) if single else X
    tips = (4, 8, 12, 16, 20)
    out = []
    for row in arr:
        h1 = row[:63].reshape(21, 3)
        h2 = row[63:].reshape(21, 3)
        has_h2 = 0.0 if np.all(h2 == 0) else 1.0
        xy = np.concatenate([h1[:, :2].flatten(), h2[:, :2].flatten()])

        d1 = [float(np.linalg.norm(h1[t, :2] - h1[0, :2])) for t in tips]
        d1 += [
            float(np.linalg.norm(h1[tips[a], :2] - h1[tips[b], :2]))
            for a in range(5)
            for b in range(a + 1, 5)
        ]
        if has_h2 > 0.5:
            d2 = [float(np.linalg.norm(h2[t, :2] - h2[0, :2])) for t in tips]
            d2 += [
                float(np.linalg.norm(h2[tips[a], :2] - h2[tips[b], :2]))
                for a in range(5)
                for b in range(a + 1, 5)
            ]
            dc = [float(np.linalg.norm(h1[t, :2] - h2[t, :2])) for t in tips]
        else:
            d2 = [0.0] * 15
            dc = [0.0] * 5

        out.append(np.concatenate([xy, d1, d2, dc, [has_h2]]))

    res = np.array(out, dtype=np.float32)
    return res[0] if single else res


# Pure-NumPy runtime now lives in naruto_features.py (reads both v1 and v2 weight files).
# Use model.featurize(raw126) instead of calling to_rich_features() directly.
from naruto_features import NumpyMLP, to_rich_features_v2  # noqa: E402,F401


def draw_hands(frame: np.ndarray, hand_landmarks_list) -> None:
    if not hand_landmarks_list:
        return
    h, w = frame.shape[:2]
    for lm in hand_landmarks_list:
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], BGR_FLAME, 2, cv2.LINE_AA)
        for idx, (x, y) in enumerate(pts):
            r = 5 if idx in (0, 4, 8, 12, 16, 20) else 3
            cv2.circle(frame, (x, y), r, BGR_WHITE, -1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), r, BGR_INK, 1, cv2.LINE_AA)
