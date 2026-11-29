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

import cv2
import paho.mqtt.client as mqtt

from config import (
    CAMERA_ID,
    DEFAULT_GESTURE_MODE,
    DEVICE_ID,
    HAND_HOLD_CONFIRM_SEC,
    HAND_INTER_DIGIT_COOLDOWN_SEC,
    MQTT_HOST,
    MQTT_PORT,
    PREVIEW_INTERVAL_SEC,
    SENSOR_INTERVAL_SEC,
    TOPIC_PI5_SENSORS,
    TOPIC_VISION_EVENTS,
    TOPIC_VISION_GESTURE,
    TOPIC_VISION_MODE,
    TOPIC_VISION_PREVIEW,
    VISION_COOLDOWN_SEC,
)
from hand_gesture import HandGestureRecognizer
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

    imu = MPU6050I2C()
    dht = DHT11Reader()
    vision = LockerVisionPipeline()
    hand_recognizer = HandGestureRecognizer(
        gesture_mode=DEFAULT_GESTURE_MODE,
        hold_confirm_sec=HAND_HOLD_CONFIRM_SEC,
        inter_digit_cooldown_sec=HAND_INTER_DIGIT_COOLDOWN_SEC,
    )

    def on_connect(cli, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            cli.subscribe(TOPIC_VISION_MODE, qos=1)
            logger.info("Subscribed to %s (active mode=%s)", TOPIC_VISION_MODE, hand_recognizer.gesture_mode)

    def on_message(cli, userdata, msg):
        if msg.topic == TOPIC_VISION_MODE:
            try:
                data = json.loads(msg.payload.decode("utf-8"))
                mode = data.get("mode", "")
                if mode in ("naruto", "pin4"):
                    hand_recognizer.set_mode(mode)
            except Exception as exc:
                logger.warning("Invalid mode payload on %s: %s", TOPIC_VISION_MODE, exc)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=DEVICE_ID)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
    client.loop_start()
    logger.info("Connecting to MQTT broker at %s:%d", MQTT_HOST, MQTT_PORT)

    last_sensor_ts = 0.0
    last_imu_poll_ts = 0.0
    last_tamper_push_ts = 0.0
    last_tamper_snap_ts = 0.0
    last_preview_ts = 0.0
    peak_imu_data = None
    frame_counter = 0

    try:
        while not stop_event.is_set():
            now = time.time()

            # 0. Fast 10 Hz MPU6050 polling so brief shakes / lifting are NEVER missed
            if now - last_imu_poll_ts >= 0.1:
                last_imu_poll_ts = now
                cur_imu = imu.read()
                if peak_imu_data is None or cur_imu["vibration_g"] > peak_imu_data["vibration_g"]:
                    peak_imu_data = cur_imu
                # Trigger immediate publish if tamper/movement detected!
                if cur_imu["tamper_detected"] and (now - last_tamper_push_ts >= 3.0):
                    last_tamper_push_ts = now
                    temp_c, humid_pct = dht.read()
                    tamper_payload = {
                        "device_id": DEVICE_ID,
                        "temp_c": temp_c,
                        "humidity_pct": humid_pct,
                        **cur_imu,
                        "timestamp": utc_now(),
                    }
                    client.publish(TOPIC_PI5_SENSORS, json.dumps(tamper_payload), qos=1)
                    logger.warning(
                        "[TAMPER!] Immediate publish Vib=%.3fg Gyro=(%.1f,%.1f,%.1f)",
                        cur_imu["vibration_g"],
                        cur_imu["gyro_x"],
                        cur_imu["gyro_y"],
                        cur_imu["gyro_z"],
                    )

            # 1. Periodic Pi 5 sensors publish (MPU6050 peak + DHT11)
            if now - last_sensor_ts >= SENSOR_INTERVAL_SEC:
                last_sensor_ts = now
                imu_data = peak_imu_data if peak_imu_data is not None else imu.read()
                peak_imu_data = None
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

            # 2. Continuous Pi Camera 3 MediaPipe 0–9 Hand Gesture + Smooth Live Preview
            frame = vision.capture_frame()
            if frame is not None:
                frame_counter += 1
                t_loop = time.perf_counter()

                annotated = frame.copy()
                hand_res = hand_recognizer.process(frame, annotated)

                elapsed_ms = (time.perf_counter() - t_loop) * 1000.0
                fps_now = round(1000.0 / elapsed_ms, 1) if elapsed_ms > 0 else 20.0

                if hand_res["confirmed_sign"] is not None:
                    gesture_payload = {
                        "device_id": CAMERA_ID,
                        "mode": "naruto",
                        "sign": hand_res["confirmed_sign"],
                        "emoji": hand_res["confirmed_emoji"],
                        "sign_index": hand_res["confirmed_sign_index"],
                        "confidence": hand_res["confidence"],
                        "fps": fps_now,
                        "timestamp": utc_now(),
                    }
                    client.publish(TOPIC_VISION_GESTURE, json.dumps(gesture_payload), qos=1)
                    logger.info(
                        "[NARUTO-OTP] Confirmed %s %s (conf=%.0f%%, %.1f FPS) -> %s",
                        hand_res["confirmed_sign"],
                        hand_res["confirmed_emoji"],
                        hand_res["confidence"] * 100.0,
                        fps_now,
                        TOPIC_VISION_GESTURE,
                    )
                elif hand_res["confirmed_digit"] is not None:
                    gesture_payload = {
                        "device_id": CAMERA_ID,
                        "mode": "pin4",
                        "digit": hand_res["confirmed_digit"],
                        "fingers": hand_res["fingers"],
                        "fps": fps_now,
                        "timestamp": utc_now(),
                    }
                    client.publish(TOPIC_VISION_GESTURE, json.dumps(gesture_payload), qos=1)
                    logger.info(
                        "[HAND-OTP] Confirmed digit=%d fingers=%s (%.1f FPS) -> %s",
                        hand_res["confirmed_digit"],
                        hand_res["fingers"],
                        fps_now,
                        TOPIC_VISION_GESTURE,
                    )

                # Publish smooth live preview frame (~12.5 FPS, compact 426x240 JPEG for low-latency Cloud stream)
                if now - last_preview_ts >= PREVIEW_INTERVAL_SEC:
                    last_preview_ts = now
                    small = cv2.resize(annotated, (426, 240))
                    preview_b64 = vision.encode_jpeg_b64(small, quality=48)
                    if preview_b64:
                        client.publish(
                            TOPIC_VISION_PREVIEW,
                            json.dumps(
                                {
                                    "device_id": CAMERA_ID,
                                    "fps": fps_now,
                                    "image_b64": preview_b64,
                                    "timestamp": utc_now(),
                                }
                            ),
                            qos=0,
                        )

            time.sleep(0.02)
    finally:
        hand_recognizer.close()
        vision.close()
        client.loop_stop()
        client.disconnect()
        logger.info("Pi 5 gateway stopped cleanly.")


if __name__ == "__main__":
    main()
    sys.exit(0)
