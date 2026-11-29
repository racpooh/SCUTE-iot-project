from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Gemini AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"

    # LINE OA Messaging API (Push + Webhook Reply)
    line_channel_access_token: str = ""
    line_channel_secret: str = ""
    line_user_id: str = ""
    otp_expire_seconds: int = 300
    project_name: str = "SCUTE"

    # MQTT
    mqtt_host: str = "mosquitto"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""

    # MQTT Topics (6 distinct topics for Smart Locker)
    topic_esp32_sensors: str = "smartlocker/esp32/sensors"
    topic_pi5_sensors: str = "smartlocker/pi5/sensors"
    topic_vision_events: str = "smartlocker/vision/events"
    topic_vision_preview: str = "smartlocker/vision/preview"
    topic_vision_gesture: str = "smartlocker/vision/gesture"
    topic_vision_mode: str = "smartlocker/vision/mode"
    topic_actuators_cmd: str = "smartlocker/esp32/actuators/cmd"
    topic_alerts: str = "smartlocker/alerts"
    default_otp_mode: str = "naruto"

    # InfluxDB 2.x
    influxdb_url: str = "http://influxdb:8086"
    influxdb_org: str = "smartlocker_org"
    influxdb_bucket: str = "smartlocker"
    influxdb_token: str = "smartlocker-super-secret-influx-token-2026"

    # Thresholds (SCUTE)
    temp_threshold_c: float = 35.0
    temp_perishable_threshold_c: float = 28.0
    vibration_threshold_g: float = 0.15
    vibration_fragile_threshold_g: float = 0.12
    light_closed_threshold_pct: float = 10.0
    light_low_threshold_pct: float = 10.0
    parcel_distance_threshold_cm: float = 30.0
    servo_lock_angle: int = 0
    servo_unlock_angle: int = 70
    door_open_timeout_sec: int = 30

    # Authorized QR / Tracking Codes
    authorized_codes: str = "SLK-2026-0001,SLK-2026-0002,PARCEL-001,DROP-OFF-01,ADMIN-UNLOCK"

    # Snapshots
    snapshot_dir: str = "/data/snapshots"

    @property
    def authorized_code_set(self) -> set[str]:
        return {c.strip().upper() for c in self.authorized_codes.split(",") if c.strip()}

    def ensure_dirs(self) -> None:
        Path(self.snapshot_dir).mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
