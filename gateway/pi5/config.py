import os
from dotenv import load_dotenv

load_dotenv()

MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
DEVICE_ID = os.getenv("PI5_DEVICE_ID", "pi5-gateway-01")
CAMERA_ID = os.getenv("PI5_CAMERA_ID", "pi5-camera-01")

TOPIC_PI5_SENSORS = "smartlocker/pi5/sensors"
TOPIC_VISION_EVENTS = "smartlocker/vision/events"
TOPIC_VISION_PREVIEW = "smartlocker/vision/preview"
TOPIC_VISION_GESTURE = "smartlocker/vision/gesture"
TOPIC_VISION_MODE = "smartlocker/vision/mode"
DEFAULT_GESTURE_MODE = os.getenv("GESTURE_MODE", "naruto")
PREVIEW_INTERVAL_SEC = float(os.getenv("PREVIEW_INTERVAL_SEC", "0.08"))
HAND_HOLD_CONFIRM_SEC = float(os.getenv("HAND_HOLD_CONFIRM_SEC", "0.9"))

# Hardware Pins (exact match to Smart Locker Wiring Sheet 2)
I2C_BUS = 1
MPU6050_ADDR = 0x68       # AD0 tied to GND
DHT11_GPIO_BCM = 4        # Physical Pin 7 (GPIO4)

# Sampling & Thresholds
SENSOR_INTERVAL_SEC = float(os.getenv("SENSOR_INTERVAL_SEC", "2.0"))
TAMPER_VIBRATION_G = float(os.getenv("TAMPER_VIBRATION_G", "0.15"))
VISION_COOLDOWN_SEC = float(os.getenv("VISION_COOLDOWN_SEC", "5.0"))
HAND_INTER_DIGIT_COOLDOWN_SEC = float(os.getenv("HAND_INTER_DIGIT_COOLDOWN_SEC", "3.0"))
CAMERA_WIDTH = int(os.getenv("CAMERA_WIDTH", "1280"))
CAMERA_HEIGHT = int(os.getenv("CAMERA_HEIGHT", "720"))
