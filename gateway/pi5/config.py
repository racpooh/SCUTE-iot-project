import os
from dotenv import load_dotenv

load_dotenv()

MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
DEVICE_ID = os.getenv("PI5_DEVICE_ID", "pi5-gateway-01")
CAMERA_ID = os.getenv("PI5_CAMERA_ID", "pi5-camera-01")

TOPIC_PI5_SENSORS = "smartlocker/pi5/sensors"
TOPIC_VISION_EVENTS = "smartlocker/vision/events"

# Hardware Pins (exact match to Smart Locker Wiring Sheet 2)
I2C_BUS = 1
MPU6050_ADDR = 0x68       # AD0 tied to GND
DHT11_GPIO_BCM = 4        # Physical Pin 7 (GPIO4)

# Sampling & Thresholds
SENSOR_INTERVAL_SEC = float(os.getenv("SENSOR_INTERVAL_SEC", "2.0"))
TAMPER_VIBRATION_G = float(os.getenv("TAMPER_VIBRATION_G", "0.8"))
VISION_COOLDOWN_SEC = float(os.getenv("VISION_COOLDOWN_SEC", "5.0"))
CAMERA_WIDTH = int(os.getenv("CAMERA_WIDTH", "640"))
CAMERA_HEIGHT = int(os.getenv("CAMERA_HEIGHT", "480"))
