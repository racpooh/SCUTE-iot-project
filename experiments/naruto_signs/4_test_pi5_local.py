"""
Step 4: Local Raspberry Pi 5 Live Test for Naruto 3-Sign Jutsu OTP (Isolated from Cloud/Production).
- Uses real Pi Camera 3 (Picamera2 + Macro Autofocus) + MediaPipe 1.2.3 Tasks API (2-hand)
- Uses pure-NumPy MLP weights (naruto_mlp_weights.npz) -> ZERO scikit-learn install needed on Pi 5!
- Streams live annotated MJPEG preview to http://<pi-ip>:8090 so you can test right from Mac Chrome!
"""

from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import random
import threading
import time

import cv2
import numpy as np

from common import (
    BGR_FLAME,
    BGR_INK,
    BGR_WHITE,
    NumpyMLP,
    SIGNS,
    TwoHandDetector,
    WEIGHTS_PATH,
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
PORT = 8090


class SharedState:
    def __init__(self, classes) -> None:
        self.lock = threading.Lock()
        self.classes = list(classes)
        self.latest_jpeg: bytes = b""
        self.otp = [random.choice(self.classes) for _ in range(OTP_LENGTH)]
        self.entered = []
        self.status_msg = f"Perform {OTP_LENGTH}-sign Jutsu OTP!"
        self.fps = 0.0
        self.hands_count = 0
        self.reset_requested = False

    def request_new_otp(self) -> None:
        with self.lock:
            self.reset_requested = True


def open_pi_camera():
    """Open Pi Camera 3 with Continuous Macro AF (RGB888 is already BGR in memory on Picamera2)."""
    try:
        from picamera2 import Picamera2
        from libcamera import controls

        cam = Picamera2()
        cfg = cam.create_preview_configuration(main={"size": (960, 540), "format": "RGB888"})
        cam.configure(cfg)
        cam.start()
        try:
            cam.set_controls(
                {
                    "AfMode": controls.AfModeEnum.Continuous,
                    "AfRange": controls.AfRangeEnum.Macro,
                    "AfSpeed": controls.AfSpeedEnum.Fast,
                }
            )
            print("[Camera] Pi Camera 3 started (960x540, Macro Autofocus ON)")
        except Exception as exc:
            print(f"[Camera] Pi Camera 3 started (AF control skipped: {exc})")
        return ("picamera2", cam)
    except Exception as exc:
        print(f"[Camera] Picamera2 unavailable ({exc}), falling back to cv2.VideoCapture(0)")
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("Could not open Pi Camera 3 or USB webcam.")
        return ("cv2", cap)


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>SCUTE Pi 5 Local — Naruto 3-Sign Jutsu Test</title>
<style>
  body { margin:0; background:#141414; color:#F7F7F7; font-family:-apple-system,BlinkMacSystemFont,sans-serif; display:flex; flex-direction:column; align-items:center; padding:18px; }
  h1 { margin:0 0 6px; font-size:20px; color:#ED7D27; letter-spacing:0.5px; }
  .sub { color:#aaa; font-size:13px; margin-bottom:14px; }
  .card { background:#1f1f1f; border:1px solid #333; border-radius:12px; padding:14px; max-width:980px; width:100%; box-sizing:border-box; }
  img { width:100%; border-radius:8px; display:block; background:#000; }
  .bar { display:flex; flex-wrap:wrap; gap:12px; align-items:center; justify-content:space-between; margin-top:12px; }
  .otp { font-size:22px; font-weight:700; }
  button { background:#ED7D27; color:#141414; border:none; padding:10px 18px; border-radius:8px; font-weight:700; font-size:15px; cursor:pointer; }
  button:hover { background:#ff9340; }
  .status { font-size:14px; color:#80e680; margin-top:6px; }
</style>
</head>
<body>
  <h1>SCUTE — Pi 5 Local Naruto 3-Sign Test</h1>
  <div class="sub">Isolated Pi Camera 3 + MediaPipe Tasks 2-Hand + Pure-NumPy MLP (Cloud/Production untouched)</div>
  <div class="card">
    <img src="/stream" alt="Live Pi Camera 3 Feed" />
    <div class="bar">
      <div>
        <div class="otp" id="otp">Loading...</div>
        <div class="status" id="status">...</div>
      </div>
      <button onclick="newOtp()">🎲 New 3-Sign Jutsu</button>
    </div>
  </div>
<script>
async function refresh() {
  try {
    const r = await fetch('/status');
    const d = await r.json();
    document.getElementById('otp').textContent = 'TARGET: ' + d.otp_display + '   |   ENTERED: ' + (d.entered_display || '...');
    document.getElementById('status').textContent = d.status_msg + '  (' + d.fps.toFixed(1) + ' FPS, Hands: ' + d.hands_count + '/2)';
  } catch (e) {}
}
async function newOtp() {
  await fetch('/new_otp', { method: 'POST' });
  refresh();
}
setInterval(refresh, 400);
refresh();
</script>
</body>
</html>
"""


def start_http_server(state: SharedState) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_GET(self):
            if self.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/status":
                with state.lock:
                    payload = {
                        "otp_display": " -> ".join(f"{SIGNS[i][1]} {SIGNS[i][0]}" for i in state.otp),
                        "entered_display": " -> ".join(f"{SIGNS[i][1]} {SIGNS[i][0]}" for i in state.entered),
                        "status_msg": state.status_msg,
                        "fps": state.fps,
                        "hands_count": state.hands_count,
                    }
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        with state.lock:
                            jpg = state.latest_jpeg
                        if jpg:
                            self.wfile.write(
                                b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                + str(len(jpg)).encode()
                                + b"\r\n\r\n"
                                + jpg
                                + b"\r\n"
                            )
                        time.sleep(0.06)
                except Exception:
                    pass
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/new_otp":
                state.request_new_otp()
                self.send_response(200)
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()

    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main() -> None:
    if not WEIGHTS_PATH.exists():
        raise FileNotFoundError(
            f"Portable weights not found at {WEIGHTS_PATH}. Run 2_train_mlp.py on Mac first."
        )

    model = NumpyMLP(WEIGHTS_PATH)
    detector = TwoHandDetector()
    cam_kind, cam = open_pi_camera()
    state = SharedState(model.classes_)
    srv = start_http_server(state)

    candidate = None
    candidate_since = 0.0
    last_seen_candidate = 0.0
    cooldown_until = 0.0
    prob_history = deque(maxlen=SMOOTH_WINDOW)

    print(f"\n=== PI 5 LOCAL NARUTO {len(model.classes_)}-SIGN ({OTP_LENGTH}-SIGN OTP) ===")
    print(f"Open in Mac Chrome:  http://pi-6733009021.local:{PORT}")
    print("Target OTP:", " -> ".join(f"{SIGNS[i][0]} {SIGNS[i][1]}" for i in state.otp))
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            t0 = time.perf_counter()
            if cam_kind == "picamera2":
                frame = cam.capture_array()
            else:
                ok, frame = cam.read()
                if not ok:
                    continue

            frame = cv2.flip(frame, 1)
            hands = detector.detect(frame)
            draw_hands(frame, hands)
            feat = extract_two_hand_features(hands)

            with state.lock:
                if state.reset_requested:
                    state.otp = [random.choice(state.classes) for _ in range(OTP_LENGTH)]
                    state.entered = []
                    state.status_msg = f"Perform {OTP_LENGTH}-sign Jutsu OTP!"
                    state.reset_requested = False
                    candidate = None
                    cooldown_until = 0.0
                    prob_history.clear()
                    print("New Target OTP:", " -> ".join(f"{SIGNS[i][0]} {SIGNS[i][1]}" for i in state.otp))

            pred_idx = None
            conf = 0.0
            top3 = []

            if feat is not None:
                vec = model.featurize(feat)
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
            with state.lock:
                otp = list(state.otp)
                entered = state.entered
                status_msg = state.status_msg

            if now >= cooldown_until and len(entered) < OTP_LENGTH:
                if pred_idx is not None:
                    if pred_idx != candidate:
                        candidate = pred_idx
                        candidate_since = now
                    last_seen_candidate = now
                    progress = min(1.0, (now - candidate_since) / HOLD_SEC)
                    if progress >= 1.0:
                        with state.lock:
                            state.entered.append(pred_idx)
                            entered = list(state.entered)
                            if len(entered) == OTP_LENGTH:
                                if entered == state.otp:
                                    state.status_msg = f"JUTSU UNLOCKED! ({OTP_LENGTH}/{OTP_LENGTH} MATCHED)"
                                    print(f"[UNLOCKED] {[SIGNS[i][0] for i in entered]}")
                                else:
                                    state.status_msg = "WRONG JUTSU! Click New 3-Sign Jutsu"
                                    print(f"[WRONG] Got {[SIGNS[i][0] for i in entered]}")
                            else:
                                print(f"[SIGN {len(entered)}/{OTP_LENGTH}] {SIGNS[pred_idx][0]} {SIGNS[pred_idx][1]}")
                            status_msg = state.status_msg
                        cooldown_until = now + GAP_SEC
                        candidate = None
                        prob_history.clear()
                elif candidate is not None:
                    if (now - last_seen_candidate) > GRACE_SEC:
                        candidate = None
                    else:
                        progress = min(1.0, (last_seen_candidate - candidate_since) / HOLD_SEC)

            fps = 1.0 / max(1e-4, time.perf_counter() - t0)
            h, w = frame.shape[:2]

            # Top HUD
            cv2.rectangle(frame, (0, 0), (w, 76), BGR_INK, -1)
            target_str = " > ".join(SIGNS[i][0] for i in otp)
            entered_str = " > ".join(SIGNS[i][0] for i in entered) if entered else "..."
            cv2.putText(
                frame,
                f"TARGET : {target_str}   ({fps:.1f} FPS | Hands: {len(hands)}/2)",
                (14, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                BGR_FLAME,
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                f"ENTERED: {entered_str}   |   {status_msg}",
                (14, 56),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.54,
                BGR_WHITE,
                1,
                cv2.LINE_AA,
            )

            # Bottom-left hold bar
            if now < cooldown_until:
                cv2.rectangle(frame, (12, h - 50), (320, h - 12), BGR_INK, -1)
                cv2.putText(
                    frame,
                    f"NEXT SIGN IN {cooldown_until - now:.1f}s",
                    (22, h - 24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (80, 230, 80),
                    2,
                    cv2.LINE_AA,
                )
            elif candidate is not None:
                cv2.rectangle(frame, (12, h - 58), (370, h - 12), BGR_INK, -1)
                cv2.putText(
                    frame,
                    f"{SIGNS[candidate][0]} ({conf*100:.0f}%) [{int(progress*100)}%]",
                    (22, h - 34),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    BGR_FLAME,
                    2,
                    cv2.LINE_AA,
                )
                cv2.rectangle(frame, (22, h - 22), (22 + int(330 * progress), h - 15), BGR_FLAME, -1)

            # Bottom-right Top-3 panel
            if top3:
                cv2.rectangle(frame, (w - 240, h - 90), (w - 12, h - 12), BGR_INK, -1)
                for rank, (cls_i, p_val) in enumerate(top3):
                    col = (80, 230, 80) if (rank == 0 and p_val >= CONF_THRESHOLD) else BGR_WHITE
                    cv2.putText(
                        frame,
                        f"{rank+1}. {SIGNS[cls_i][0]:8s} {p_val*100:4.0f}%",
                        (w - 228, h - 64 + rank * 22),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.52,
                        col,
                        1 if rank > 0 else 2,
                        cv2.LINE_AA,
                    )

            ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ok_jpg:
                with state.lock:
                    state.latest_jpeg = buf.tobytes()
                    state.fps = fps
                    state.hands_count = len(hands)
    except KeyboardInterrupt:
        print("\nStopping Pi 5 local Naruto test...")
    finally:
        srv.shutdown()
        if cam_kind == "picamera2":
            cam.stop()
        else:
            cam.release()
        detector.close()


if __name__ == "__main__":
    main()
