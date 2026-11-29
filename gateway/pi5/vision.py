"""
Pi Camera 3 + OpenCV + QR Code + RapidOCR Vision Pipeline
  - Uses Picamera2 on Raspberry Pi 5 (CSI CAM/DISP 0), falls back to OpenCV VideoCapture(0) on desktop.
  - Applies CLAHE low-light enhancement + OpenCV QRCodeDetector + Pretrained RapidOCR (ONNX).
"""

import base64
import logging
import time
from typing import Optional

import cv2
import numpy as np

from config import CAMERA_HEIGHT, CAMERA_WIDTH

logger = logging.getLogger(__name__)


class LockerVisionPipeline:
    def __init__(self) -> None:
        self.picam2 = None
        self.cap = None
        self.qr_detector = cv2.QRCodeDetector()
        self.ocr = None
        self._init_camera()
        self._init_ocr()

    def _init_camera(self) -> None:
        try:
            from picamera2 import Picamera2

            self.picam2 = Picamera2()
            cfg = self.picam2.create_preview_configuration(
                main={"size": (CAMERA_WIDTH, CAMERA_HEIGHT), "format": "RGB888"}
            )
            self.picam2.configure(cfg)
            self.picam2.start()
            try:
                from libcamera import controls

                # Pi Camera 3 (imx708) has motorized autofocus — enable Continuous Macro focus!
                self.picam2.set_controls(
                    {
                        "AfMode": controls.AfModeEnum.Continuous,
                        "AfRange": controls.AfRangeEnum.Macro,
                        "AfSpeed": controls.AfSpeedEnum.Fast,
                    }
                )
                logger.info("Pi Camera 3 Continuous Macro Autofocus enabled")
            except Exception as af_exc:
                logger.warning("Could not enable Pi Camera 3 autofocus controls: %s", af_exc)
            time.sleep(0.5)
            logger.info("Pi Camera 3 initialized via Picamera2 (%dx%d)", CAMERA_WIDTH, CAMERA_HEIGHT)
            return
        except Exception as exc:
            logger.info("Picamera2 unavailable (%s), falling back to OpenCV VideoCapture(0)", exc)

        self.cap = cv2.VideoCapture(0)
        if self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
            logger.info("OpenCV VideoCapture(0) opened")
        else:
            logger.warning("No camera detected!")

    def _init_ocr(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR

            self.ocr = RapidOCR()
            logger.info("RapidOCR (ONNX pretrained model) loaded successfully")
        except Exception as exc:
            logger.warning("RapidOCR unavailable (%s); QR-only mode active", exc)
            self.ocr = None

    def capture_frame(self) -> Optional[np.ndarray]:
        if self.picam2 is not None:
            # Picamera2 "RGB888" is already in BGR byte order (native OpenCV format)
            return self.picam2.capture_array()
        if self.cap is not None and self.cap.isOpened():
            ok, frame = self.cap.read()
            return frame if ok else None
        return None

    @staticmethod
    def preprocess_for_scan(frame: np.ndarray) -> np.ndarray:
        """Apply CLAHE on L-channel to improve QR/label readability in dim locker lighting."""
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l_enh = clahe.apply(l_ch)
        merged = cv2.merge((l_enh, a_ch, b_ch))
        return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)

    def analyze_frame(self, frame: np.ndarray, run_ocr: bool = True) -> dict:
        t0 = time.perf_counter()
        enhanced = self.preprocess_for_scan(frame)
        annotated = frame.copy()

        # 1. OpenCV QR Code Detection
        qr_data = None
        qr_text, points, _ = self.qr_detector.detectAndDecode(enhanced)
        if qr_text:
            qr_data = qr_text.strip()
            if points is not None and len(points) > 0:
                pts = points[0].astype(int)
                cv2.polylines(annotated, [pts], True, (0, 255, 0), 2)
                cv2.putText(
                    annotated,
                    f"QR: {qr_data}",
                    (pts[0][0], max(20, pts[0][1] - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2,
                )

        # 2. Pretrained RapidOCR for shipping label text
        ocr_lines: list[str] = []
        confidences: list[float] = []
        if run_ocr and self.ocr is not None:
            result, _ = self.ocr(enhanced)
            if result:
                for item in result:
                    box, text, score = item[0], str(item[1]).strip(), float(item[2])
                    if score >= 0.45 and text:
                        ocr_lines.append(text)
                        confidences.append(score)
                        pts = np.array(box, dtype=np.int32)
                        cv2.polylines(annotated, [pts], True, (255, 180, 0), 1)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        fps = 1000.0 / elapsed_ms if elapsed_ms > 0 else 0.0
        avg_conf = (
            1.0
            if qr_data and not confidences
            else (sum(confidences) / len(confidences) if confidences else 0.0)
        )

        return {
            "qr_data": qr_data,
            "ocr_text": " | ".join(ocr_lines) if ocr_lines else None,
            "confidence": round(avg_conf, 3),
            "fps": round(fps, 2),
            "inference_ms": round(elapsed_ms, 1),
            "annotated_frame": annotated,
        }

    @staticmethod
    def encode_jpeg_b64(frame: np.ndarray, quality: int = 75) -> str:
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if not ok:
            return ""
        return base64.b64encode(buf.tobytes()).decode("ascii")

    def close(self) -> None:
        if self.picam2 is not None:
            self.picam2.stop()
        if self.cap is not None:
            self.cap.release()
