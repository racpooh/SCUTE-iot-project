"""
Step 3: Live Local Webcam Test for Naruto Hand Signs + 4-Sign Jutsu OTP
Includes:
  - 5-frame rolling probability smoothing (eliminates single-frame flicker)
  - 0.25s dropout grace period (momentary hand occlusion won't reset hold timer)
  - Top-3 live confidence readout for easy debugging
Controls:
  - R : Generate a new random 4-sign Jutsu OTP
  - Q / ESC : Quit
"""

from collections import deque
import random
import subprocess
import time

import cv2
import numpy as np

from common import (
    BGR_FLAME,
    BGR_INK,
    BGR_WHITE,
    NumpyMLP,
    WEIGHTS_PATH,
    SIGNS,
    TwoHandDetector,
    draw_hands,
    extract_two_hand_features,
    to_rich_features,
)

CONF_THRESHOLD = 0.55
SMOOTH_WINDOW = 5
HOLD_SEC = 0.85
GRACE_SEC = 0.25
GAP_SEC = 1.8
OTP_LENGTH = 3


def play_sound(sound_name: str) -> None:
    try:
        subprocess.Popen(
            ["afplay", f"/System/Library/Sounds/{sound_name}.aiff"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def main() -> None:
    # v2: load the same portable NumPy weights the Pi 5 uses (works for v1 and v2 weight files)
    if not WEIGHTS_PATH.exists():
        raise FileNotFoundError(f"Weights not found at {WEIGHTS_PATH}. Run 2_train_mlp_v2.py first.")
    model = NumpyMLP(WEIGHTS_PATH)
    classes = [int(c) for c in model.classes_]
    use_rich = True

    detector = TwoHandDetector()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open Mac webcam (index 0).")

    otp = [random.choice(classes) for _ in range(OTP_LENGTH)]
    entered = []
    candidate = None
    candidate_since = 0.0
    last_seen_candidate = 0.0
    cooldown_until = 0.0
    prob_history = deque(maxlen=SMOOTH_WINDOW)
    status_msg = f"Perform {OTP_LENGTH}-sign Jutsu OTP!"

    print(f"\n=== LIVE NARUTO {len(classes)}-SIGN TEST (Smoothed) ===")
    print("Active Signs:", ", ".join(f"{SIGNS[i][0]} {SIGNS[i][1]}" for i in classes))
    print("Target OTP  :", " -> ".join(f"{SIGNS[i][0]} {SIGNS[i][1]}" for i in otp))
    print("Press [R] for new random OTP | [Q] to quit\n")

    try:
        while True:
            t0 = time.perf_counter()
            ok, frame = cap.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)
            hands = detector.detect(frame)

            draw_hands(frame, hands)
            feat = extract_two_hand_features(hands)

            pred_idx = None
            conf = 0.0
            top3 = []

            if feat is not None:
                vec = model.featurize(feat) if hasattr(model, "featurize") else (to_rich_features(feat) if use_rich else feat)
                probs = model.predict_proba(vec.reshape(1, -1))[0]
                prob_history.append(probs)
                avg_probs = np.mean(prob_history, axis=0)
                order = np.argsort(avg_probs)[::-1]
                top3 = [(int(model.classes_[p]), float(avg_probs[p])) for p in order[:3]]
                best_cls, best_conf = top3[0]
                conf = best_conf
                if best_conf >= CONF_THRESHOLD:
                    pred_idx = best_cls
            else:
                prob_history.clear()

            now = time.time()
            progress = 0.0
            if now >= cooldown_until and len(entered) < OTP_LENGTH:
                if pred_idx is not None:
                    if pred_idx != candidate:
                        candidate = pred_idx
                        candidate_since = now
                    last_seen_candidate = now
                    progress = min(1.0, (now - candidate_since) / HOLD_SEC)
                    if progress >= 1.0:
                        entered.append(pred_idx)
                        cooldown_until = now + GAP_SEC
                        candidate = None
                        prob_history.clear()
                        if len(entered) == OTP_LENGTH:
                            if entered == otp:
                                status_msg = f"JUTSU UNLOCKED! ({OTP_LENGTH}/{OTP_LENGTH} MATCHED)"
                                play_sound("Glass")
                            else:
                                status_msg = "WRONG JUTSU! Press R to retry"
                                play_sound("Basso")
                        else:
                            play_sound("Pop")
                elif candidate is not None:
                    # Grace period before resetting hold timer on momentary occlusion
                    if (now - last_seen_candidate) > GRACE_SEC:
                        candidate = None
                    else:
                        progress = min(1.0, (last_seen_candidate - candidate_since) / HOLD_SEC)

            fps = 1.0 / max(1e-4, time.perf_counter() - t0)
            h, w = frame.shape[:2]

            # Top HUD
            cv2.rectangle(frame, (0, 0), (w, 82), BGR_INK, -1)
            target_str = " > ".join(SIGNS[i][0] for i in otp)
            entered_str = " > ".join(SIGNS[i][0] for i in entered) if entered else "..."
            cv2.putText(
                frame,
                f"TARGET : {target_str}   ({fps:.1f} FPS | Hands: {len(hands)}/2)",
                (14, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.60,
                BGR_FLAME,
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                f"ENTERED: {entered_str}   |   {status_msg}",
                (14, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56,
                BGR_WHITE,
                1,
                cv2.LINE_AA,
            )

            # Bottom-left prediction + hold bar
            if now < cooldown_until:
                msg = f"NEXT SIGN IN {cooldown_until - now:.1f}s"
                cv2.rectangle(frame, (12, h - 52), (340, h - 12), BGR_INK, -1)
                cv2.putText(frame, msg, (22, h - 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (80, 230, 80), 2, cv2.LINE_AA)
            elif candidate is not None:
                cv2.rectangle(frame, (12, h - 62), (390, h - 12), BGR_INK, -1)
                cv2.putText(
                    frame,
                    f"{SIGNS[candidate][0]} ({conf*100:.0f}%) [{int(progress*100)}%]",
                    (22, h - 35),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    BGR_FLAME,
                    2,
                    cv2.LINE_AA,
                )
                cv2.rectangle(frame, (22, h - 24), (22 + int(350 * progress), h - 16), BGR_FLAME, -1)

            # Bottom-right Top-3 live confidence debug panel
            if top3:
                cv2.rectangle(frame, (w - 250, h - 94), (w - 12, h - 12), BGR_INK, -1)
                for rank, (cls_i, p_val) in enumerate(top3):
                    col = (80, 230, 80) if (rank == 0 and p_val >= CONF_THRESHOLD) else BGR_WHITE
                    cv2.putText(
                        frame,
                        f"{rank+1}. {SIGNS[cls_i][0]:8s} {p_val*100:4.0f}%",
                        (w - 238, h - 68 + rank * 24),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        col,
                        1 if rank > 0 else 2,
                        cv2.LINE_AA,
                    )

            cv2.imshow(f"SCUTE Naruto {len(classes)}-Sign Local Test (R=new OTP, Q=quit)", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("r"), ord("R")):
                otp = [random.choice(classes) for _ in range(OTP_LENGTH)]
                entered = []
                candidate = None
                cooldown_until = 0.0
                prob_history.clear()
                status_msg = f"Perform {OTP_LENGTH}-sign Jutsu OTP!"
                print("New Target OTP:", " -> ".join(f"{SIGNS[i][0]} {SIGNS[i][1]}" for i in otp))
            elif key in (ord("q"), ord("Q"), 27):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()


if __name__ == "__main__":
    main()
