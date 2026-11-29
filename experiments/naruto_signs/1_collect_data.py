"""
Step 1: Automated Solo 2-Hand Landmark Collector for 12 Naruto Hand Signs.
Controls:
  - Press [1..9, 0, -, =] : Select sign -> 3s countdown -> auto-capture 80 samples -> auto-save & wait for next key
  - Press [X]             : Clear samples for the last-selected sign (if you want to redo it)
  - Press [ESC]           : Cancel current countdown/capture
  - Press [Q]             : Save & Quit
"""

import argparse
import subprocess
import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from common import (
    BGR_FLAME,
    BGR_INK,
    BGR_WHITE,
    DATA_DIR,
    DATASET_PATH,
    SIGNS,
    TwoHandDetector,
    draw_hands,
    extract_two_hand_features,
)

COUNTDOWN_SEC = 3.0
SAMPLES_PER_BURST = 80
CAPTURE_INTERVAL_SEC = 0.05  # ~20 samples/sec -> ~4 seconds per sign so you can tilt/rotate hands

KEY_TO_IDX = {ord(key_char): idx for idx, (_, _, key_char) in enumerate(SIGNS)}


def play_sound(sound_name: str) -> None:
    """Non-blocking macOS system sound cue (silently skipped if unavailable)."""
    try:
        subprocess.Popen(
            ["afplay", f"/System/Library/Sounds/{sound_name}.aiff"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def save_dataset(dataset_path: Path, X_list, y_list) -> None:
    if not X_list:
        return
    np.savez_compressed(
        dataset_path,
        X=np.array(X_list, dtype=np.float32),
        y=np.array(y_list, dtype=np.int64),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect Naruto 12-Sign landmark dataset")
    parser.add_argument(
        "set_id",
        nargs="?",
        default=None,
        help="Dataset set name, e.g. 01, 02, 03 (saves to data/naruto_landmarks_<set_id>.npz)",
    )
    args = parser.parse_args()

    if args.set_id:
        dataset_path = DATA_DIR / f"naruto_landmarks_{args.set_id}.npz"
        set_label = f"SET {args.set_id}"
    else:
        dataset_path = DATASET_PATH
        set_label = "DEFAULT"

    detector = TwoHandDetector()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError(
            "Could not open Mac webcam (index 0). Check macOS Camera permission for Terminal/VS Code."
        )

    X_list = []
    y_list = []
    if dataset_path.exists():
        prev = np.load(dataset_path)
        X_list = list(prev["X"])
        y_list = list(prev["y"])
        print(f"Loaded existing dataset [{set_label}]: {len(y_list)} samples from {dataset_path}")

    # State machine: "IDLE" | "COUNTDOWN" | "CAPTURING"
    state = "IDLE"
    current_idx: Optional[int] = None
    countdown_end = 0.0
    last_tick_sec = 0
    burst_X = []
    last_capture_ts = 0.0
    banner_msg = f"[{set_label}] Press [1-9, 0, -, =] to auto-record"
    banner_col = BGR_FLAME

    print(f"\n=== NARUTO 12-SIGN AUTO DATA COLLECTOR ({set_label}) ===")
    print(f"Target file: {dataset_path}")
    for name, emoji, key_char in SIGNS:
        print(f"  Press [{key_char}] -> {name:8s} {emoji}  (3s countdown -> auto-capture {SAMPLES_PER_BURST} samples)")
    print("  Press [X] -> Clear last sign | [ESC] -> Cancel burst | [Q] -> Save & Exit\n")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                continue
            frame = cv2.flip(frame, 1)
            hands = detector.detect(frame)

            draw_hands(frame, hands)
            feat = extract_two_hand_features(hands)
            num_hands = len(hands)
            now = time.time()

            # State transitions
            if state == "COUNTDOWN":
                rem = countdown_end - now
                sec_ceil = int(np.ceil(rem))
                if sec_ceil != last_tick_sec and sec_ceil > 0:
                    last_tick_sec = sec_ceil
                    play_sound("Tink")
                if rem <= 0:
                    state = "CAPTURING"
                    burst_X = []
                    last_capture_ts = 0.0
                    play_sound("Pop")
            elif state == "CAPTURING":
                if feat is not None and (now - last_capture_ts) >= CAPTURE_INTERVAL_SEC:
                    burst_X.append(feat)
                    last_capture_ts = now
                    if len(burst_X) >= SAMPLES_PER_BURST:
                        X_list.extend(burst_X)
                        y_list.extend([current_idx] * len(burst_X))
                        save_dataset(dataset_path, X_list, y_list)
                        sign_name = SIGNS[current_idx][0]
                        total_for_sign = sum(1 for yy in y_list if yy == current_idx)
                        banner_msg = f"DONE: {sign_name} ({total_for_sign} saved) - Press next key!"
                        banner_col = (80, 230, 80)
                        print(f"[SAVED] {sign_name}: +{len(burst_X)} (total {total_for_sign})")
                        play_sound("Glass")
                        burst_X = []
                        state = "IDLE"

            # HUD overlay
            counts = [sum(1 for yy in y_list if yy == i) for i in range(len(SIGNS))]
            h, w = frame.shape[:2]

            cv2.rectangle(frame, (0, 0), (w, 96), BGR_INK, -1)

            if state == "IDLE":
                top_txt = f"{banner_msg}   |   Hands: {num_hands}/2"
                top_col = banner_col
            elif state == "COUNTDOWN":
                sign_name, _, key_char = SIGNS[current_idx]
                rem_int = max(1, int(np.ceil(countdown_end - now)))
                top_txt = f"[{key_char}] {sign_name}  |  GET READY IN {rem_int}...  |  Hands: {num_hands}/2"
                top_col = (0, 215, 255)
            else:
                sign_name, _, key_char = SIGNS[current_idx]
                top_txt = f"[{key_char}] RECORDING {sign_name}: {len(burst_X)}/{SAMPLES_PER_BURST}  |  Move angle slightly!"
                top_col = (80, 230, 80)

            cv2.putText(frame, top_txt, (14, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.64, top_col, 2, cv2.LINE_AA)

            # 2-row compact status for all 12 signs
            row1 = "  ".join(f"[{SIGNS[i][2]}]{SIGNS[i][0][:3]}:{counts[i]}" for i in range(6))
            row2 = "  ".join(f"[{SIGNS[i][2]}]{SIGNS[i][0][:3]}:{counts[i]}" for i in range(6, 12))
            cv2.putText(frame, row1, (14, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.48, BGR_WHITE, 1, cv2.LINE_AA)
            cv2.putText(frame, row2, (14, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.48, BGR_WHITE, 1, cv2.LINE_AA)

            # Center overlay for Countdown / Progress Bar
            if state == "COUNTDOWN":
                rem_int = max(1, int(np.ceil(countdown_end - now)))
                sign_name = SIGNS[current_idx][0]
                cv2.putText(
                    frame,
                    f"{rem_int}",
                    (w // 2 - 40, h // 2 + 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    4.5,
                    (0, 215, 255),
                    8,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    frame,
                    f"POSE: {sign_name}",
                    (w // 2 - 140, h // 2 + 85),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.0,
                    BGR_WHITE,
                    2,
                    cv2.LINE_AA,
                )
            elif state == "CAPTURING":
                prog = len(burst_X) / float(SAMPLES_PER_BURST)
                bar_w = int((w - 80) * prog)
                cv2.rectangle(frame, (40, h - 46), (w - 40, h - 22), BGR_INK, -1)
                cv2.rectangle(frame, (40, h - 46), (40 + bar_w, h - 22), (80, 230, 80), -1)
                cv2.rectangle(frame, (40, h - 46), (w - 40, h - 22), BGR_WHITE, 2)
                if feat is None:
                    cv2.putText(
                        frame,
                        "NO HANDS DETECTED - SHOW BOTH HANDS",
                        (w // 2 - 220, h - 60),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 80, 255),
                        2,
                        cv2.LINE_AA,
                    )

            cv2.imshow("Naruto 12-Sign Auto Collector (1-9,0,-,= | X=clear | Q=quit)", frame)
            key = cv2.waitKey(1) & 0xFF

            if key in KEY_TO_IDX and state == "IDLE":
                current_idx = KEY_TO_IDX[key]
                state = "COUNTDOWN"
                countdown_end = now + COUNTDOWN_SEC
                last_tick_sec = 0
                burst_X = []
                print(f"[COUNTDOWN] Starting {SIGNS[current_idx][0]} {SIGNS[current_idx][1]} in {int(COUNTDOWN_SEC)}s...")
            elif key == 27 and state != "IDLE":  # ESC cancels current burst
                state = "IDLE"
                burst_X = []
                banner_msg = "Cancelled! Press a key [1-9, 0, -, =] to start"
                banner_col = BGR_FLAME
            elif key in (ord("x"), ord("X")) and state == "IDLE" and current_idx is not None:
                before = len(y_list)
                kept = [(x, y) for x, y in zip(X_list, y_list) if y != current_idx]
                X_list = [x for x, _ in kept]
                y_list = [y for _, y in kept]
                save_dataset(dataset_path, X_list, y_list)
                removed = before - len(y_list)
                banner_msg = f"Cleared {SIGNS[current_idx][0]} (-{removed} samples)"
                banner_col = BGR_FLAME
                print(f"[CLEARED] {SIGNS[current_idx][0]} (-{removed})")
            elif key in (ord("q"), ord("Q")):
                save_dataset(dataset_path, X_list, y_list)
                print(f"\nSaved total {len(y_list)} samples to {dataset_path}")
                for i, (name, emoji, key_char) in enumerate(SIGNS):
                    c = sum(1 for yy in y_list if yy == i)
                    if c > 0:
                        print(f"  [{key_char}] {name:8s} {emoji}: {c} samples")
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()


if __name__ == "__main__":
    main()
