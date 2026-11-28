"""
Raspberry Pi 5 Gateway Main Runner
  - Reads MPU6050 (I2C 0x68) & DHT11 (GPIO4) -> publishes to `smartlocker/pi5/sensors`
  - Captures Pi Camera 3 frames -> runs OpenCV QR + RapidOCR -> publishes to `smartlocker/vision/events`
  - On MPU6050 tamper detection -> immediately captures & publishes a security snapshot
"""

import json
import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from config import (
    CAMERA_ID,
    DEVICE_ID,
    MQTT_HOST,
    MQTT_PORT,
    SENSOR_INTERVAL_SEC,
    TOPIC_PI5_SENSORS,
    TOPIC_VISION_EVENTS,
    VISION_COOLDOWN_SEC,
)
from sensors import DHT11Reader, MPU6050I2C
from vision import LockerVisionPipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("pi5-gateway")

stop_event = threading.Event()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> None:
    def handle_sig(signum, frame):
        logger.info("Shutting down Pi 5 gateway...")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=DEVICE_ID)
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    client.loop_start()
    logger.info("Connecting to MQTT broker at %s:%d", MQTT_HOST, MQTT_PORT)

    imu = MPU6050I2C()
    dht = DHT11Reader()
    vision = LockerVisionPipeline()

    last_sensor_ts = 0.0
    last_scan_publish_ts = 0.0
    last_tamper_snap_ts = 0.0
    frame_counter = 0

    try:
        while not stop_event.is_set():
            now = time.time()

            # 1. Read & publish Pi 5 sensors (MPU6050 + DHT11)
            if now - last_sensor_ts >= SENSOR_INTERVAL_SEC:
                last_sensor_ts = now
                imu_data = imu.read()
                temp_c, humid_pct = dht.read()
                sensor_payload = {
                    "device_id": DEVICE_ID,
                    "temp_c": temp_c,
                    "humidity_pct": humid_pct,
                    **imu_data,
                    "timestamp": utc_now(),
                }
                client.publish(TOPIC_PI5_SENSORS, json.dumps(sensor_payload), qos=0)
                logger.info(
                    "[SENSORS] T=%.1fC H=%.1f%% Vib=%.3fg Tamper=%s",
                    temp_c,
                    humid_pct,
                    imu_data["vibration_g"],
                    imu_data["tamper_detected"],
                )

                # If tamper detected, capture & publish security snapshot immediately
                if imu_data["tamper_detected"] and (now - last_tamper_snap_ts >= 10.0):
                    last_tamper_snap_ts = now
                    frame = vision.capture_frame()
                    if frame is not None:
                        b64 = vision.encode_jpeg_b64(frame)
                        tamper_evt = {
                            "device_id": CAMERA_ID,
                            "event_type": "tamper_snapshot",
                            "qr_data": None,
                            "ocr_text": None,
                            "confidence": 1.0,
                            "fps": 0.0,
                            "inference_ms": 0.0,
                            "image_b64": b64,
                            "timestamp": utc_now(),
                        }
                        client.publish(TOPIC_VISION_EVENTS, json.dumps(tamper_evt), qos=1)
                        logger.warning("[VISION] Published tamper_snapshot to %s", TOPIC_VISION_EVENTS)

            # 2. Continuous Pi Camera 3 QR / OCR scan
            frame = vision.capture_frame()
            if frame is not None:
                frame_counter += 1
                # Run OCR every 5th frame to keep QR detection fast & CPU cool on Pi 5
                run_ocr = (frame_counter % 5 == 0)
                res = vision.analyze_frame(frame, run_ocr=run_ocr)

                detected_something = bool(res["qr_data"]) or (
                    res["ocr_text"] is not None and len(res["ocr_text"]) >= 6
                )
                if detected_something and (now - last_scan_publish_ts >= VISION_COOLDOWN_SEC):
                    # If QR was detected on a non-OCR frame, run OCR once on this exact frame too
                    if not run_ocr and vision.ocr is not None:
                        res = vision.analyze_frame(frame, run_ocr=True)

                    last_scan_publish_ts = now
                    b64 = vision.encode_jpeg_b64(res["annotated_frame"])
                    vision_payload = {
                        "device_id": CAMERA_ID,
                        "event_type": "scan",
                        "qr_data": res["qr_data"],
                        "ocr_text": res["ocr_text"],
                        "confidence": res["confidence"],
                        "fps": res["fps"],
                        "inference_ms": res["inference_ms"],
                        "image_b64": b64,
                        "timestamp": utc_now(),
                    }
                    client.publish(TOPIC_VISION_EVENTS, json.dumps(vision_payload), qos=1)
                    logger.info(
                        "[VISION] Published scan QR=%s OCR=%s (%.1f FPS)",
                        res["qr_data"],
                        (res["ocr_text"] or "")[:40],
                        res["fps"],
                    )

            time.sleep(0.05)
    finally:
        vision.close()
        client.loop_stop()
        client.disconnect()
        logger.info("Pi 5 gateway stopped cleanly.")


if __name__ == "__main__":
    main()
    sys.exit(0)
