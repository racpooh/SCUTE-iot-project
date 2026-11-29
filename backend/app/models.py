from datetime import datetime, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ESP32SensorPayload(BaseModel):
    device_id: str = "esp32-locker-01"
    distance_cm: float = 0.0
    parcel_present: bool = False
    door_open: bool = False
    ldr_raw: int = 0
    light_pct: float = 0.0
    lock_state: Literal["locked", "unlocked"] = "locked"
    servo_angle: int = 0
    led_on: bool = False
    timestamp: str = Field(default_factory=utc_now_iso)


class Pi5SensorPayload(BaseModel):
    device_id: str = "pi5-gateway-01"
    temp_c: float = 0.0
    humidity_pct: float = 0.0
    accel_x: float = 0.0
    accel_y: float = 0.0
    accel_z: float = 1.0
    gyro_x: float = 0.0
    gyro_y: float = 0.0
    gyro_z: float = 0.0
    vibration_g: float = 0.0
    tamper_detected: bool = False
    timestamp: str = Field(default_factory=utc_now_iso)


class VisionEventPayload(BaseModel):
    device_id: str = "pi5-camera-01"
    event_type: Literal["scan", "tamper_snapshot", "manual_capture"] = "scan"
    qr_data: Optional[str] = None
    ocr_text: Optional[str] = None
    confidence: float = 0.0
    fps: float = 0.0
    inference_ms: float = 0.0
    image_b64: Optional[str] = None
    timestamp: str = Field(default_factory=utc_now_iso)


class AIParcelAnalysis(BaseModel):
    provider: str = "gemini"
    model: str = "gemini-3.8-flash"
    tracking_id: Optional[str] = None
    courier: Optional[str] = None
    recipient: Optional[str] = None
    fragile: bool = False
    perishable: bool = False
    condition: str = "intact"
    summary: str = ""
    raw_used_fallback: bool = False


class ProcessedVisionEvent(BaseModel):
    event_id: str
    device_id: str
    event_type: str
    qr_data: Optional[str] = None
    ocr_text: Optional[str] = None
    confidence: float
    fps: float
    inference_ms: float
    authorized: bool
    action_taken: str
    snapshot_url: Optional[str] = None
    ai_analysis: Optional[AIParcelAnalysis] = None
    timestamp: str


class ActuatorCommand(BaseModel):
    servo: Optional[Literal["lock", "unlock"]] = None
    servo_angle: Optional[int] = Field(default=None, ge=0, le=180)
    led: Optional[bool] = None
    buzzer: Optional[
        Literal[
            "off",
            "success",
            "warn",
            "alarm",
            "digit_0",
            "digit_1",
            "digit_2",
            "digit_3",
            "digit_4",
            "digit_5",
            "digit_6",
            "digit_7",
            "digit_8",
            "digit_9",
        ]
    ] = None
    reason: str = "manual"
    source: str = "dashboard"
    timestamp: str = Field(default_factory=utc_now_iso)


class AlertEvent(BaseModel):
    alert_id: str
    severity: Literal["info", "warning", "critical"] = "warning"
    category: str
    title: str
    message: str
    ai_summary: Optional[str] = None
    snapshot_url: Optional[str] = None
    timestamp: str = Field(default_factory=utc_now_iso)


class AuthorizedCodeRequest(BaseModel):
    code: str


class OTPModeRequest(BaseModel):
    mode: Literal["naruto", "pin4"]


class HandGesturePayload(BaseModel):
    device_id: str = "pi5-camera-01"
    mode: Literal["naruto", "pin4"] = "pin4"
    digit: Optional[int] = Field(default=None, ge=0, le=9)
    sign: Optional[str] = None
    emoji: Optional[str] = None
    sign_index: Optional[int] = Field(default=None, ge=0, le=11)
    confidence: float = 0.0
    fingers: list[int] = Field(default_factory=list)
    fps: float = 0.0
    timestamp: str = Field(default_factory=utc_now_iso)


class HandOTPState(BaseModel):
    active: bool = False
    mode: Literal["naruto", "pin4"] = "naruto"
    required_length: int = 3
    code: Optional[str] = None
    code_items: list[dict[str, str]] = Field(default_factory=list)
    entered_digits: str = ""
    entered_items: list[dict[str, str]] = Field(default_factory=list)
    status: Literal["idle", "waiting", "verified", "expired", "wrong"] = "idle"
    expires_at: Optional[float] = None
    remaining_sec: int = 0
    last_detected_digit: Optional[int] = None
    last_detected_sign: Optional[str] = None
    last_detected_emoji: Optional[str] = None
    line_sent: bool = False
    parcel_info: str = ""


class SystemStateSnapshot(BaseModel):
    esp32: Optional[ESP32SensorPayload] = None
    pi5: Optional[Pi5SensorPayload] = None
    latest_vision: Optional[ProcessedVisionEvent] = None
    hand_otp: HandOTPState
    active_thresholds: dict[str, Any]
    authorized_codes: list[str]
    mqtt_connected: bool
    influx_connected: bool
    gemini_configured: bool
    line_configured: bool
    topic_stats: dict[str, int]
    recent_alerts: list[AlertEvent]
    recent_visions: list[ProcessedVisionEvent]
