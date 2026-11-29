# Naruto sign model v2: cross-person results

All numbers below are real runs on the existing `data/naruto_landmarks_01/02/03.npz` (2,880 frames, no re-recording), evaluated leave-one-person-out (train on 2 people, test on the 3rd).

## Headline

| | v1 (`2_train_mlp.py`) | v2 (`2_train_mlp_v2.py`) |
|---|---|---|
| Unseen person 1 | 75.4% | **91.3%** |
| Unseen person 2 | 74.3% | **81.0%** |
| Unseen person 3 | 86.3% | **87.2%** |
| **Mean cross-person** | **78.7%** | **86.5%** |
| Nested GroupKFold (hyperparameters also chosen without the test person) | n/a | 84.5% |
| Weights file | 92 KB | 299 KB (3 MLPs, float16) |
| NumPy features + inference per frame | ~0.1 ms | ~0.2-0.4 ms on the cloud CPU used for testing (not yet timed on the Pi 5) |

Per-sign cross-person accuracy, v1 → v2: OX 36 → 67%, TIGER 52 → 59%, RAM 58 → 83%, DOG 55 → 97%. DRAGON, RAT and HORSE are 99.6-100%, and MONKEY and BIRD are around 93%.

Remaining confusions: TIGER ↔ RAM (70 of 240 TIGER frames), OX → MONKEY/DOG, and HARE/BOAR → DOG. Person 2 does OX, MONKEY and HARE noticeably differently from the other two people.

## What made the difference (ablation, mean of 2 seeds)

| Change | Cross-person |
|---|---|
| v1 features, v1 augmentation | 76.2% |
| + synthetic 1-hand dropout | 81.3% |
| v2 per-hand invariant features + dropout | 84.6% |
| + dropout keeps *both* hands as separate samples | 85.8% |
| + small independent per-hand rotation (±8.6°) | 86.2% |
| + L2 alpha 1e-2, 3-MLP ensemble (final script) | 86.5% |

These did not help: larger rotation, more jitter, aspect/shear warps, random inter-hand offsets, a wider network (256-128), and a 5-model ensemble (all within ±1% noise).

**The biggest gain came from synthetic hand dropout.** Each 2-hand frame is also turned into a "left hand only" and a "right hand only" frame, re-normalised exactly the way the live extractor does it when MediaPipe loses a hand.

## Live inference settings (in `gateway/pi5/hand_gesture.py`)

- **Temperature T = 2.6**, fitted on unseen-person predictions. Raw MLP probabilities are overconfident, so after scaling, a value like 0.9 is closer to a real 90%.
- **Gating: accept a frame only if p1 ≥ 0.60 and p1 − p2 ≥ 0.25**, after EMA smoothing (α = 0.35). At frame level on unseen people:

| p1 ≥ | p1 − p2 ≥ | frames accepted | accepted frames correct |
|---|---|---|---|
| 0.5 | 0.0 | 89% | 90.9% |
| 0.6 | 0.2 | 82% | 93.9% |
| 0.7 | 0.3 | 73% | 96.1% |
| 0.8 | 0.4 | 59% | 97.1% |

  The 0.9 s hold-to-confirm and the 3-sign sequence filter much more on top of this. If false triggers still happen in the demo, raise the thresholds to 0.7/0.3. If signs feel slow to lock in, lower `hold_confirm_sec` before you lower the thresholds.
- **Fewer TIGER/RAM confusions in the demo:** the OTP generator could avoid putting TIGER and RAM in the same code, and the same for OX and MONKEY. This is optional and not implemented.

## Files

- `naruto_features.py` (new): pure-NumPy `to_rich_features_v2` (355 dims), the old `to_rich_features_v1`, and `NumpyMLP`, which reads both old single-model and new ensemble weight files. Use `model.featurize(raw126)` or `model.predict_raw(raw126)`.
- `2_train_mlp_v2.py` (new): leave-one-person-out report, optional `--tune` (nested GroupKFold), temperature fit, export, and a NumPy-vs-sklearn check.
- `common.py`, `3_test_live.py`, `4_test_pi5_local.py`: now use `naruto_features.NumpyMLP` / `model.featurize`. The originals are in `v1_backup/`.
- `data/naruto_mlp_weights.npz`: v2 weights. The previous file is `data/naruto_mlp_weights_v1_backup.npz`.
- `gateway/pi5/hand_gesture.py`: v2 features + ensemble inlined (still one file), EMA + margin gating. It still loads old v1 weights. The previous file is `hand_gesture_v1_backup.py`.
