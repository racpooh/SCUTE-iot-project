"""
End-to-End Smart Locker IoT Simulator
Simulates ESP32-S3, Raspberry Pi 5, and Pi Camera 3 over MQTT so you can test the
entire Backend + InfluxDB + Gemini AI + React Dashboard without physical hardware.

Usage:
  python scripts/simulate_iot.py --host localhost --port 1883
"""

import argparse
import base64
import io
import json
import random
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from PIL import Image, ImageDraw

TOPIC_ESP32 = "smartlocker/esp32/sensors"
TOPIC_PI5 = "smartlocker/pi5/sensors"
TOPIC_VISION = "smartlocker/vision/events"
TOPIC_CMD = "smartlocker/esp32/actuators/cmd"
TOPIC_ALERTS = "smartlocker/alerts"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_label_jpeg_b64(title: str, tracking: str, subtitle: str) -> str:
    img = Image.new("RGB", (640, 400), color=(245, 245, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 620, 380], outline=(30, 41, 59), width=4)
    draw.text((45, 50), f"SMART LOCKER SHIPPING LABEL", fill=(15, 23, 42))
    draw.text((45, 110), f"COURIER : {title}", fill=(30, 64, 175))
    draw.text((45, 160), f"TRACKING: {tracking}", fill=(15, 23, 42))
    draw.text((45, 220), f"NOTE    : {subtitle}", fill=(185, 28, 28))
    draw.text((45, 310), f"CAPTURED: {utc_now()[:19]}Z", fill=(100, 116, 139))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Locker IoT Simulator")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--cycles", type=int, default=0, help="0 = run forever")
    args = parser.parse_args()

    state = {
        "lock_state": "locked",
        "led_on": False,
        "door_open": False,
        "parcel_present": False,
    }

    def on_connect(client, userdata, flags, reason_code, properties=None):
        print(f"[SIM] Connected to MQTT {args.host}:{args.port} (rc={reason_code})")
        client.subscribe([(TOPIC_CMD, 1), (TOPIC_ALERTS, 1)])

    def on_message(client, userdata, msg):
        payload = json.loads(msg.payload.decode("utf-8"))
        if msg.topic == TOPIC_CMD:
            print(f"[ESP32-SIM RX CMD] {payload}")
            if "servo" in payload:
                state["lock_state"] = "unlocked" if payload["servo"] == "unlock" else "locked"
            if "led" in payload:
                state["led_on"] = bool(payload["led"])
        elif msg.topic == TOPIC_ALERTS:
            print(f"[ALERT-SUB] [{payload.get('severity', '').upper()}] {payload.get('title')}: {payload.get('message')}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smartlocker-simulator")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.host, args.port, keepalive=60)
    client.loop_start()

    step = 0
    try:
        while args.cycles == 0 or step < args.cycles:
            step += 1

            # Periodic ESP32 telemetry
            dist = round(random.uniform(10.0, 18.0), 1) if state["parcel_present"] else round(random.uniform(35.0, 42.0), 1)
            light = round(random.uniform(70.0, 90.0) if state["led_on"] else random.uniform(15.0, 35.0), 1)
            esp_payload = {
                "device_id": "esp32-locker-01",
                "distance_cm": dist,
                "parcel_present": state["parcel_present"],
                "door_open": state["door_open"],
                "ldr_raw": int((100.0 - light) / 100.0 * 4095),
                "light_pct": light,
                "lock_state": state["lock_state"],
                "led_on": state["led_on"],
                "timestamp": utc_now(),
            }
            client.publish(TOPIC_ESP32, json.dumps(esp_payload))

            # Periodic Pi 5 telemetry (simulate tamper spike on step 12)
            tamper = (step % 15 == 12) and state["lock_state"] == "locked"
            vib = round(random.uniform(1.1, 1.8), 3) if tamper else round(random.uniform(0.01, 0.08), 3)
            temp = round(random.uniform(25.5, 29.5), 1)
            pi5_payload = {
                "device_id": "pi5-gateway-01",
                "temp_c": temp,
                "humidity_pct": round(random.uniform(52.0, 62.0), 1),
                "accel_x": round(random.uniform(-0.05, 0.05), 3),
                "accel_y": round(random.uniform(-0.05, 0.05), 3),
                "accel_z": round(1.0 + vib, 3),
                "gyro_x": 0.1,
                "gyro_y": -0.1,
                "gyro_z": 0.0,
                "vibration_g": vib,
                "tamper_detected": tamper,
                "timestamp": utc_now(),
            }
            client.publish(TOPIC_PI5, json.dumps(pi5_payload))

            # Trigger realistic Vision + Gemini AI scan events
            if step % 15 == 3:
                print("[SIM] Sending AUTHORIZED FRAGILE parcel scan...")
                state["parcel_present"] = True
                evt = {
                    "device_id": "pi5-camera-01",
                    "event_type": "scan",
                    "qr_data": "SLK-2026-0001",
                    "ocr_text": "KERRY EXPRESS | SLK-2026-0001 | FRAGILE HANDLE WITH CARE",
                    "confidence": 0.96,
                    "fps": 14.8,
                    "inference_ms": 67.5,
                    "image_b64": make_label_jpeg_b64("KERRY EXPRESS", "SLK-2026-0001", "FRAGILE - HANDLE WITH CARE"),
                    "timestamp": utc_now(),
                }
                client.publish(TOPIC_VISION, json.dumps(evt), qos=1)
            elif step % 15 == 8:
                print("[SIM] Sending UNAUTHORIZED QR scan...")
                state["lock_state"] = "locked"
                evt = {
                    "device_id": "pi5-camera-01",
                    "event_type": "scan",
                    "qr_data": "UNKNOWN-9999",
                    "ocr_text": "UNREGISTERED PARCEL UNKNOWN-9999",
                    "confidence": 0.89,
                    "fps": 13.5,
                    "inference_ms": 74.1,
                    "image_b64": make_label_jpeg_b64("UNKNOWN COURIER", "UNKNOWN-9999", "UNREGISTERED CODE"),
                    "timestamp": utc_now(),
                }
                client.publish(TOPIC_VISION, json.dumps(evt), qos=1)

            time.sleep(2.0)
    except KeyboardInterrupt:
        print("\n[SIM] Stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
