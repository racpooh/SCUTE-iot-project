import asyncio
import base64
import json
import logging
import random
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Any, Callable, Coroutine, Optional

import paho.mqtt.client as mqtt

from .ai_service import ai_service
from .config import settings
from .influx_client import influx_store
from .line_service import line_service
from .models import (
    ActuatorCommand,
    AlertEvent,
    ESP32SensorPayload,
    HandGesturePayload,
    HandOTPState,
    Pi5SensorPayload,
    ProcessedVisionEvent,
    SystemStateSnapshot,
    VisionEventPayload,
    utc_now_iso,
)

logger = logging.getLogger(__name__)

NARUTO_SIGNS: list[dict[str, str]] = [
    {"sign": "DRAGON", "emoji": "🐉"},
    {"sign": "TIGER", "emoji": "🐯"},
    {"sign": "DOG", "emoji": "🐶"},
    {"sign": "RAT", "emoji": "🐭"},
    {"sign": "RAM", "emoji": "🐏"},
    {"sign": "HORSE", "emoji": "🐴"},
    {"sign": "MONKEY", "emoji": "🐒"},
    {"sign": "BIRD", "emoji": "🐦"},
    {"sign": "OX", "emoji": "🐂"},
    {"sign": "SERPENT", "emoji": "🐍"},
    {"sign": "HARE", "emoji": "🐰"},
    {"sign": "BOAR", "emoji": "🐗"},
]
NARUTO_EMOJI_MAP = {s["sign"]: s["emoji"] for s in NARUTO_SIGNS}


class SmartLockerController:
    """Subscribes to MQTT topics, runs closed-loop automation + Gemini AI, stores to InfluxDB, and broadcasts via WebSocket."""

    def __init__(self) -> None:
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="smartlocker-backend-server")
        if settings.mqtt_username:
            self.client.username_pw_set(settings.mqtt_username, settings.mqtt_password)

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        self.mqtt_connected = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._ws_broadcast: Optional[Callable[[dict[str, Any]], Coroutine[Any, Any, None]]] = None

        # Latest live state
        self.latest_esp32: Optional[ESP32SensorPayload] = None
        self.latest_pi5: Optional[Pi5SensorPayload] = None
        self.latest_vision: Optional[ProcessedVisionEvent] = None

        # Dynamic thresholds (adapted by Gemini AI when fragile/perishable parcel is scanned)
        self.temp_threshold_c: float = settings.temp_threshold_c
        self.vibration_threshold_g: float = settings.vibration_threshold_g
        self.light_low_threshold_pct: float = settings.light_low_threshold_pct
        self.perishable_mode: bool = False
        self.fragile_mode: bool = False

        # Authorized codes (editable from dashboard)
        self.authorized_codes: set[str] = set(settings.authorized_code_set)

        # Ring buffers for UI
        self.recent_alerts: deque[AlertEvent] = deque(maxlen=50)
        self.recent_visions: deque[ProcessedVisionEvent] = deque(maxlen=30)
        self.in_memory_esp32: deque[dict[str, Any]] = deque(maxlen=300)
        self.in_memory_pi5: deque[dict[str, Any]] = deque(maxlen=300)

        # Topic counters (great for MQTT rubric proof)
        self.topic_stats: dict[str, int] = {
            settings.topic_esp32_sensors: 0,
            settings.topic_pi5_sensors: 0,
            settings.topic_vision_events: 0,
            settings.topic_vision_gesture: 0,
            settings.topic_actuators_cmd: 0,
            settings.topic_alerts: 0,
        }

        # Dual-Mode Hand Gesture OTP State (naruto = 3-sign Jutsu default, pin4 = 4-digit backup)
        self.otp_mode: str = settings.default_otp_mode if settings.default_otp_mode in ("naruto", "pin4") else "naruto"
        self.otp_code: Optional[str] = None
        self.otp_code_items: list[dict[str, str]] = []
        self.otp_entered: str = ""
        self.otp_entered_items: list[dict[str, str]] = []
        self.otp_status: str = "idle"
        self.otp_expires_at: Optional[float] = None
        self.otp_last_digit: Optional[int] = None
        self.otp_last_sign: Optional[str] = None
        self.otp_last_emoji: Optional[str] = None
        self.otp_line_sent: bool = False
        self.otp_parcel_info: str = ""

        # Cooldowns & timers
        self._door_opened_at: Optional[float] = None
        self._last_alert_ts: dict[str, float] = {}
        self._auto_led_active: bool = False
        self._was_sealed_locked: bool = False
        self._door_opened_while_unlocked: bool = False

    def attach_runtime(
        self,
        loop: asyncio.AbstractEventLoop,
        ws_broadcast: Callable[[dict[str, Any]], Coroutine[Any, Any, None]],
    ) -> None:
        self._loop = loop
        self._ws_broadcast = ws_broadcast

    def start(self) -> None:
        influx_store.connect()
        try:
            self.client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=60)
            self.client.loop_start()
            logger.info("MQTT loop started targeting %s:%s", settings.mqtt_host, settings.mqtt_port)
        except Exception as exc:
            logger.error("Failed to start MQTT client: %s", exc)

    def stop(self) -> None:
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass

    def _broadcast(self, event_name: str, data: Any) -> None:
        if self._loop and self._ws_broadcast:
            payload = {"type": event_name, "data": data}
            asyncio.run_coroutine_threadsafe(self._ws_broadcast(payload), self._loop)

    def _on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        self.mqtt_connected = reason_code == 0
        logger.info("MQTT connected=%s (reason=%s)", self.mqtt_connected, reason_code)
        if self.mqtt_connected:
            topics = [
                (settings.topic_esp32_sensors, 0),
                (settings.topic_pi5_sensors, 0),
                (settings.topic_vision_events, 1),
                (settings.topic_vision_preview, 0),
                (settings.topic_vision_gesture, 1),
            ]
            client.subscribe(topics)
            logger.info("Subscribed to topics: %s", [t[0] for t in topics])
            # Publish current active OTP mode (retained) so Pi 5 syncs automatically on connect
            client.publish(
                settings.topic_vision_mode,
                json.dumps({"mode": self.otp_mode}),
                qos=1,
                retain=True,
            )
            self._broadcast("system_status", {"mqtt_connected": True})

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None) -> None:
        self.mqtt_connected = False
        logger.warning("MQTT disconnected (reason=%s)", reason_code)
        self._broadcast("system_status", {"mqtt_connected": False})

    def _on_message(self, client, userdata, msg: mqtt.MQTTMessage) -> None:
        topic = msg.topic
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except Exception as exc:
            logger.warning("Invalid JSON on %s: %s", topic, exc)
            return

        if topic == settings.topic_vision_preview:
            self._broadcast("camera_preview", payload)
            return

        self.topic_stats[topic] = self.topic_stats.get(topic, 0) + 1

        try:
            if topic == settings.topic_esp32_sensors:
                self._handle_esp32_sensors(payload)
            elif topic == settings.topic_pi5_sensors:
                self._handle_pi5_sensors(payload)
            elif topic == settings.topic_vision_events:
                threading.Thread(target=self._handle_vision_event, args=(payload,), daemon=True).start()
            elif topic == settings.topic_vision_gesture:
                self._handle_hand_gesture(payload)
        except Exception:
            logger.exception("Unhandled error in MQTT handler for topic %s", topic)

    # ------------------------------------------------------------------
    # Handlers for each MQTT source
    # ------------------------------------------------------------------
    def _handle_esp32_sensors(self, raw: dict[str, Any]) -> None:
        data = ESP32SensorPayload(**raw)
        # Apply SCUTE parcel threshold (< 30 cm) consistently on backend too
        data.parcel_present = data.distance_cm < settings.parcel_distance_threshold_cm
        self.latest_esp32 = data
        influx_store.write_esp32(data)
        self.in_memory_esp32.append(
            {
                "time": data.timestamp,
                "distance_cm": data.distance_cm,
                "light_pct": data.light_pct,
                "door_open": 1 if data.door_open else 0,
                "parcel_present": 1 if data.parcel_present else 0,
            }
        )
        self._broadcast("esp32_sensors", data.model_dump())

        # SCUTE Auto-Lock Workflow:
        # While unlocked (70 deg), wait for door to be opened (KY-021 OPEN),
        # then as soon as door closes (KY-021 CLOSED), auto-lock Servo back to 0 deg!
        if data.lock_state == "unlocked":
            if data.door_open:
                self._door_opened_while_unlocked = True
            elif self._door_opened_while_unlocked and not data.door_open:
                self._door_opened_while_unlocked = False
                self.publish_actuator_command(
                    ActuatorCommand(
                        servo="lock",
                        servo_angle=settings.servo_lock_angle,
                        buzzer="success",
                        reason="Auto-lock: door closed after unlock",
                        source="automation",
                    )
                )
        else:
            self._door_opened_while_unlocked = False

        # SCUTE Rule 1 & 2:
        # Sealed & Locked = Lock(MG90S)==locked AND Door(KY-021)==CLOSED AND Light(LDR)<10%
        is_sealed_locked = (
            data.lock_state == "locked"
            and (not data.door_open)
            and (data.light_pct < settings.light_closed_threshold_pct)
        )
        if is_sealed_locked and not self._was_sealed_locked:
            self._was_sealed_locked = True
            parcel_note = (
                f"มีของที่ต้องการเก็บแล้ว ({data.distance_cm:.1f} cm)"
                if data.parcel_present
                else "ยังไม่มีของในกล่อง"
            )
            if self._emit_alert(
                category="sealed_locked",
                severity="info",
                title=f"{settings.project_name} ปิดล็อกสนิทแล้ว",
                message=f"ฝาปิดสนิท (แสง {data.light_pct:.1f}% < 10%) • {parcel_note}",
                cooldown_sec=20,
            ):
                line_service.send_sealed_locked(
                    has_parcel=data.parcel_present,
                    distance_cm=data.distance_cm,
                )
        elif not is_sealed_locked:
            self._was_sealed_locked = False

        # Rule 1: Door left open too long (respects 30s cooldown for both alert & buzzer)
        now = time.time()
        if data.door_open:
            if self._door_opened_at is None:
                self._door_opened_at = now
            elif now - self._door_opened_at >= settings.door_open_timeout_sec:
                if self._emit_alert(
                    category="door_open_timeout",
                    severity="warning",
                    title="Locker Door Left Open",
                    message=f"Door has been open for over {settings.door_open_timeout_sec}s.",
                    cooldown_sec=30,
                ):
                    self.publish_actuator_command(
                        ActuatorCommand(buzzer="warn", reason="Door left open timeout", source="automation")
                    )
        else:
            self._door_opened_at = None

        # Reset AI adaptive modes if parcel removed and door closed
        if not data.parcel_present and not data.door_open and (self.perishable_mode or self.fragile_mode):
            self.perishable_mode = False
            self.fragile_mode = False
            self.temp_threshold_c = settings.temp_threshold_c
            self.vibration_threshold_g = settings.vibration_threshold_g

    def _handle_pi5_sensors(self, raw: dict[str, Any]) -> None:
        data = Pi5SensorPayload(**raw)
        self.latest_pi5 = data
        influx_store.write_pi5(data)
        self.in_memory_pi5.append(
            {
                "time": data.timestamp,
                "temp_c": data.temp_c,
                "humidity_pct": data.humidity_pct,
                "vibration_g": data.vibration_g,
                "tamper_detected": 1 if data.tamper_detected else 0,
            }
        )
        self._broadcast("pi5_sensors", data.model_dump())

        # SCUTE Rule 3: Vibration >= 0.15g -> Buzzer alarm + LINE OA alert ("มีคนกำลังเคลื่อนย้ายกล่องเก็บของนะ รีบกลับมาเช็คด่วน")
        if data.tamper_detected or data.vibration_g >= self.vibration_threshold_g:
            if self._emit_alert(
                category="tamper",
                severity="critical",
                title=f"{settings.project_name} ตรวจพบการเคลื่อนย้าย/แรงสั่น!",
                message=(
                    f"มีคนกำลังเคลื่อนย้ายกล่องเก็บของ (แรงสั่น {data.vibration_g:.2f}g "
                    f"เกินเกณฑ์ {self.vibration_threshold_g:.2f}g) รีบกลับมาเช็คด่วน!"
                ),
                cooldown_sec=15,
                push_line=False,
            ):
                line_service.send_vibration_alert(data.vibration_g)
                self.publish_actuator_command(
                    ActuatorCommand(buzzer="alarm", reason="MPU6050 vibration >= 0.15g", source="automation")
                )

        # Rule 4: High temperature alert (tighter when Gemini detects perishable parcel!)
        if data.temp_c >= self.temp_threshold_c:
            mode_note = " (Perishable parcel mode active!)" if self.perishable_mode else ""
            self._emit_alert(
                category="temperature",
                severity="warning",
                title="High Locker Temperature",
                message=f"DHT11 temperature {data.temp_c:.1f}°C exceeded {self.temp_threshold_c:.1f}°C{mode_note}.",
                cooldown_sec=30,
            )

    def _handle_vision_event(self, raw: dict[str, Any]) -> None:
        data = VisionEventPayload(**raw)
        event_id = uuid.uuid4().hex[:12]

        # Decode and save snapshot image if provided
        image_bytes: Optional[bytes] = None
        snapshot_url: Optional[str] = None
        if data.image_b64:
            try:
                b64_clean = data.image_b64.split(",")[-1]
                image_bytes = base64.b64decode(b64_clean)
                snap_path = Path(settings.snapshot_dir) / f"{event_id}.jpg"
                snap_path.write_bytes(image_bytes)
                snapshot_url = f"/api/snapshots/{event_id}.jpg"
            except Exception as exc:
                logger.warning("Failed to save snapshot image: %s", exc)

        # Call Gemini Vision AI Service (Criterion 7.2)
        ai_result = ai_service.analyze_vision_event(
            image_bytes=image_bytes,
            qr_data=data.qr_data,
            ocr_text=data.ocr_text,
            event_type=data.event_type,
        )

        # Authorization check & closed-loop system behavior (Criterion 8)
        candidate_codes = [
            (data.qr_data or "").strip().upper(),
            (ai_result.tracking_id or "").strip().upper(),
        ]
        ocr_upper = (data.ocr_text or "").upper()
        authorized = any(c in self.authorized_codes for c in candidate_codes if c) or any(
            code in ocr_upper for code in self.authorized_codes
        )

        action_taken = "logged_only"
        if data.event_type == "tamper_snapshot":
            action_taken = "security_snapshot_logged_and_alarm"
            self._emit_alert(
                category="tamper_vision",
                severity="critical",
                title="Security Snapshot Analyzed",
                message=ai_result.summary,
                ai_summary=ai_result.summary,
                snapshot_url=snapshot_url,
                cooldown_sec=5,
                push_line=False,
            )
        elif authorized:
            action_taken = "unlock_servo_success_beep"
            self.publish_actuator_command(
                ActuatorCommand(
                    servo="unlock",
                    buzzer="success",
                    reason=f"Authorized scan: {data.qr_data or ai_result.tracking_id}",
                    source="vision_ai",
                )
            )
            # Auto-generate 4-digit Hand Gesture OTP (5 min) & notify owner via LINE OA!
            parcel_desc = f"{data.qr_data or ai_result.tracking_id or 'Parcel'} ({ai_result.courier or 'Courier'})"
            self.generate_hand_otp(parcel_info=parcel_desc)
            # AI-adaptive monitoring thresholds!
            if ai_result.perishable:
                self.perishable_mode = True
                self.temp_threshold_c = settings.temp_perishable_threshold_c
                self._emit_alert(
                    category="ai_policy",
                    severity="info",
                    title="AI Activated Perishable Mode",
                    message=f"Gemini detected perishable parcel. Temp alert tightened to {self.temp_threshold_c}°C.",
                    ai_summary=ai_result.summary,
                    snapshot_url=snapshot_url,
                    cooldown_sec=0,
                )
            if ai_result.fragile:
                self.fragile_mode = True
                self.vibration_threshold_g = settings.vibration_fragile_threshold_g
                self._emit_alert(
                    category="ai_policy",
                    severity="info",
                    title="AI Activated Fragile Mode",
                    message=f"Gemini detected fragile parcel. Vibration alert tightened to {self.vibration_threshold_g}g.",
                    ai_summary=ai_result.summary,
                    snapshot_url=snapshot_url,
                    cooldown_sec=0,
                )
        else:
            action_taken = "deny_keep_locked_alarm_beep"
            self.publish_actuator_command(
                ActuatorCommand(
                    servo="lock",
                    buzzer="alarm",
                    reason=f"Unauthorized QR/Label: {data.qr_data or data.ocr_text or 'unreadable'}",
                    source="vision_ai",
                )
            )
            self._emit_alert(
                category="unauthorized_scan",
                severity="warning",
                title="Unauthorized QR / Label Scan",
                message=f"Rejected code '{data.qr_data or data.ocr_text or 'N/A'}'. Locker remains locked.",
                ai_summary=ai_result.summary,
                snapshot_url=snapshot_url,
                cooldown_sec=3,
            )

        processed = ProcessedVisionEvent(
            event_id=event_id,
            device_id=data.device_id,
            event_type=data.event_type,
            qr_data=data.qr_data,
            ocr_text=data.ocr_text,
            confidence=data.confidence,
            fps=data.fps,
            inference_ms=data.inference_ms,
            authorized=authorized,
            action_taken=action_taken,
            snapshot_url=snapshot_url,
            ai_analysis=ai_result,
            timestamp=data.timestamp,
        )

        self.latest_vision = processed
        self.recent_visions.appendleft(processed)
        influx_store.write_vision(processed)
        self._broadcast("vision_event", processed.model_dump())

    # ------------------------------------------------------------------
    # Dual-Mode Hand Gesture OTP (Naruto 3-Sign Default / PIN-4 Backup) + LINE OA
    # ------------------------------------------------------------------
    def get_otp_state(self) -> HandOTPState:
        now = time.time()
        remaining = 0
        if self.otp_expires_at is not None and self.otp_status in {"waiting", "wrong"}:
            remaining = max(0, int(self.otp_expires_at - now))
            if remaining == 0:
                self.otp_status = "expired"
        active = self.otp_status in {"waiting", "wrong"} and remaining > 0
        req_len = 3 if self.otp_mode == "naruto" else 4
        return HandOTPState(
            active=active,
            mode=self.otp_mode,  # type: ignore[arg-type]
            required_length=req_len,
            code=self.otp_code,
            code_items=list(self.otp_code_items),
            entered_digits=self.otp_entered,
            entered_items=list(self.otp_entered_items),
            status=self.otp_status,  # type: ignore[arg-type]
            expires_at=self.otp_expires_at,
            remaining_sec=remaining,
            last_detected_digit=self.otp_last_digit,
            last_detected_sign=self.otp_last_sign,
            last_detected_emoji=self.otp_last_emoji,
            line_sent=self.otp_line_sent,
            parcel_info=self.otp_parcel_info,
        )

    def set_otp_mode(self, mode: str) -> HandOTPState:
        if mode not in ("naruto", "pin4"):
            return self.get_otp_state()
        self.otp_mode = mode
        self.otp_code = None
        self.otp_code_items = []
        self.otp_entered = ""
        self.otp_entered_items = []
        self.otp_status = "idle"
        self.otp_expires_at = None
        self.otp_line_sent = False
        if self.mqtt_connected:
            self.client.publish(
                settings.topic_vision_mode,
                json.dumps({"mode": mode}),
                qos=1,
                retain=True,
            )
        logger.info("Switched SCUTE OTP mode -> %s", mode.upper())
        state = self.get_otp_state()
        self._broadcast("hand_otp", state.model_dump())
        return state

    def generate_hand_otp(self, parcel_info: str = "", send_push: bool = True) -> HandOTPState:
        if self.otp_mode == "naruto":
            chosen = random.sample(NARUTO_SIGNS, 3)
            self.otp_code_items = [dict(x) for x in chosen]
            self.otp_code = " ".join(x["emoji"] for x in chosen)
        else:
            pin = f"{random.randint(0, 9999):04d}"
            self.otp_code = pin
            self.otp_code_items = [{"sign": d, "emoji": d} for d in pin]

        self.otp_entered = ""
        self.otp_entered_items = []
        self.otp_status = "waiting"
        self.otp_expires_at = time.time() + settings.otp_expire_seconds
        self.otp_last_digit = None
        self.otp_last_sign = None
        self.otp_last_emoji = None
        self.otp_parcel_info = parcel_info

        if send_push:
            sent, detail = line_service.send_otp(
                code=self.otp_code,
                expire_minutes=max(1, settings.otp_expire_seconds // 60),
                parcel_info=parcel_info,
                mode=self.otp_mode,
                code_items=self.otp_code_items,
            )
            self.otp_line_sent = sent
            logger.info("Generated %s OTP=%s (LINE push=%s: %s)", self.otp_mode, self.otp_code, sent, detail)
        else:
            self.otp_line_sent = True
            logger.info("Generated %s OTP=%s (will be sent via LINE Reply API)", self.otp_mode, self.otp_code)
        state = self.get_otp_state()
        self._broadcast("hand_otp", state.model_dump())
        return state

    def clear_hand_otp(self, cancel: bool = False) -> HandOTPState:
        self.otp_entered = ""
        self.otp_entered_items = []
        if cancel:
            self.otp_code = None
            self.otp_code_items = []
            self.otp_status = "idle"
            self.otp_expires_at = None
        elif self.otp_status == "wrong":
            self.otp_status = "waiting"
        state = self.get_otp_state()
        self._broadcast("hand_otp", state.model_dump())
        return state

    def _handle_hand_gesture(self, raw: dict[str, Any]) -> None:
        data = HandGesturePayload(**raw)

        if data.mode == "naruto" and data.sign:
            emoji = data.emoji or NARUTO_EMOJI_MAP.get(data.sign, "🥷")
            self.otp_last_sign = data.sign
            self.otp_last_emoji = emoji
            buzzer_tone = f"digit_{(data.sign_index or 0) % 10}"
            incoming_item = {"sign": data.sign, "emoji": emoji}
            incoming_label = f"{emoji} {data.sign}"
        elif data.digit is not None:
            self.otp_last_digit = data.digit
            buzzer_tone = f"digit_{data.digit}"
            incoming_item = {"sign": str(data.digit), "emoji": str(data.digit)}
            incoming_label = str(data.digit)
        else:
            return

        # Ignore gestures from a mismatched mode while keeping live indicator updated
        if data.mode != self.otp_mode:
            self._broadcast("hand_otp", self.get_otp_state().model_dump())
            return

        otp_state = self.get_otp_state()
        if not otp_state.active or not self.otp_code:
            self._broadcast("hand_otp", self.get_otp_state().model_dump())
            return

        req_len = 3 if self.otp_mode == "naruto" else 4
        self.otp_entered_items.append(incoming_item)
        if self.otp_mode == "naruto":
            self.otp_entered = " ".join(x["emoji"] for x in self.otp_entered_items)
        else:
            self.otp_entered += incoming_item["sign"]
        self.otp_status = "waiting"

        # Play unique C-major scale note for intermediate inputs
        if len(self.otp_entered_items) < req_len:
            self.publish_actuator_command(
                ActuatorCommand(
                    buzzer=buzzer_tone,  # type: ignore[arg-type]
                    reason=f"OTP step #{len(self.otp_entered_items)} = {incoming_label}",
                    source="hand_gesture_otp",
                )
            )
        else:
            matched = [x["sign"] for x in self.otp_entered_items] == [x["sign"] for x in self.otp_code_items]
            if matched:
                self.otp_status = "verified"
                self.publish_actuator_command(
                    ActuatorCommand(
                        servo="unlock",
                        servo_angle=settings.servo_unlock_angle,
                        buzzer="success",
                        reason=f"{self.otp_mode.upper()} OTP verified ({self.otp_code})",
                        source="hand_gesture_otp",
                    )
                )
                line_service.send_pickup_success(self.otp_code, mode=self.otp_mode)
                self._emit_alert(
                    category="hand_otp_verified",
                    severity="info",
                    title="Naruto Jutsu OTP Verified!" if self.otp_mode == "naruto" else "Hand Gesture OTP Verified!",
                    message=f"{self.otp_code} matched. Locker unlocked ({settings.servo_unlock_angle}°)!",
                    cooldown_sec=0,
                )
            else:
                wrong_try = self.otp_entered
                self.otp_status = "wrong"
                self.otp_entered = ""
                self.otp_entered_items = []
                self.publish_actuator_command(
                    ActuatorCommand(
                        servo="lock",
                        servo_angle=0,
                        buzzer="alarm",
                        reason=f"Wrong {self.otp_mode.upper()} OTP ({wrong_try})",
                        source="hand_gesture_otp",
                    )
                )
                line_service.send_alert("Wrong Hand Gesture OTP", f"Entered '{wrong_try}' did not match active OTP.")
                self._emit_alert(
                    category="hand_otp_wrong",
                    severity="warning",
                    title="Wrong Hand Gesture OTP",
                    message=f"Entered '{wrong_try}' did not match. Retry within remaining time.",
                    cooldown_sec=2,
                )

        self._broadcast("hand_otp", self.get_otp_state().model_dump())

    def handle_line_user_message(self, text: str) -> str:
        """Handles incoming LINE OA chat messages: keyword commands + Gemini 3.8 natural Thai Q&A."""
        clean = (text or "").strip()
        lower = clean.lower()
        name = settings.project_name

        # Keyword 0: Switch OTP Mode via LINE OA
        if any(k in lower for k in ["โหมดนารูโตะ", "naruto", "ประสานอิน"]):
            self.set_otp_mode("naruto")
            return f"🥷 เปลี่ยน {name} เป็นโหมด Naruto 3-Sign Jutsu แล้วครับ! พิมพ์ 'ขอรหัส' เพื่อรับคาถา 3 ท่าได้เลย"
        if any(k in lower for k in ["โหมดตัวเลข", "pin4", "pin 4", "backup"]):
            self.set_otp_mode("pin4")
            return f"🔢 เปลี่ยน {name} เป็นโหมด Backup (รหัสตัวเลข 4 หลัก 0–9) แล้วครับ! พิมพ์ 'ขอรหัส' เพื่อรับ PIN 4 หลักได้เลย"

        # Keyword 1: Close / Lock immediately -> Servo 0 deg
        if any(k in lower for k in ["ปิด", "ล็อก", "ล็อค", "lock", "close"]):
            self.publish_actuator_command(
                ActuatorCommand(
                    servo="lock",
                    servo_angle=settings.servo_lock_angle,
                    buzzer="success",
                    reason=f"LINE OA command: {clean}",
                    source="line_oa",
                )
            )
            return f"🔒 รับทราบครับ! สั่งปิดล็อก {name} (Servo {settings.servo_lock_angle}°) ให้เรียบร้อยแล้วครับ"

        # Keyword 2: Request Hand Gesture OTP (send once via Reply API, no duplicate Push!)
        if any(k in lower for k in ["ขอรหัส", "otp", "รหัส", "รับของ", "เปิด"]):
            state = self.generate_hand_otp(parcel_info="LINE OA Request", send_push=False)
            mins = max(1, settings.otp_expire_seconds // 60)
            if state.mode == "naruto" and state.code_items:
                seq = " → ".join(f"{it['emoji']} {it['sign']}" for it in state.code_items)
                return (
                    f"🥷 {name} — รหัสประสานอินรับของ (Naruto Jutsu OTP)\n\n"
                    f"รหัส 3 ท่า: 【 {seq} 】\n"
                    f"⏱️ กรุณาทำท่าประสานอิน 3 ท่าหน้ากล้องทีละท่า (ค้าง ~1 วิ / เว้นจังหวะ 2.5 วิ) ภายใน {mins} นาทีครับ"
                )
            spaced = " ".join(list(state.code or "0000"))
            return (
                f"🔐 {name} — รหัสภาษามือรับของ (Hand OTP Backup)\n\n"
                f"รหัส 4 หลัก: 【 {spaced} 】\n"
                f"⏱️ กรุณาทำท่ามือ 0–9 หน้ากล้องทีละตัว (เว้นจังหวะตัวละ 2.5 วิ) ภายใน {mins} นาทีครับ"
            )

        # General natural-language status Q&A powered by Gemini 3.8
        snapshot = self.get_state_snapshot().model_dump()
        return ai_service.chat_with_locker(clean, snapshot)

    # ------------------------------------------------------------------
    # Publishing commands & alerts
    # ------------------------------------------------------------------
    def publish_actuator_command(self, cmd: ActuatorCommand) -> None:
        payload_dict = {k: v for k, v in cmd.model_dump().items() if v is not None}
        if self.mqtt_connected:
            self.client.publish(settings.topic_actuators_cmd, json.dumps(payload_dict), qos=1)
        self.topic_stats[settings.topic_actuators_cmd] = self.topic_stats.get(settings.topic_actuators_cmd, 0) + 1
        influx_store.write_actuator(cmd)
        self._broadcast("actuator_cmd", payload_dict)

    def _emit_alert(
        self,
        category: str,
        severity: str,
        title: str,
        message: str,
        ai_summary: Optional[str] = None,
        snapshot_url: Optional[str] = None,
        cooldown_sec: int = 10,
        push_line: bool = True,
    ) -> bool:
        now = time.time()
        last = self._last_alert_ts.get(category, 0)
        if cooldown_sec > 0 and (now - last) < cooldown_sec:
            return False
        self._last_alert_ts[category] = now

        alert = AlertEvent(
            alert_id=uuid.uuid4().hex[:10],
            severity=severity,  # type: ignore[arg-type]
            category=category,
            title=title,
            message=message,
            ai_summary=ai_summary,
            snapshot_url=snapshot_url,
            timestamp=utc_now_iso(),
        )
        self.recent_alerts.appendleft(alert)
        influx_store.write_alert(alert)
        if self.mqtt_connected:
            self.client.publish(settings.topic_alerts, alert.model_dump_json(), qos=1)
        self.topic_stats[settings.topic_alerts] = self.topic_stats.get(settings.topic_alerts, 0) + 1
        if severity == "critical" and push_line:
            line_service.send_alert(title, message)
        self._broadcast("alert", alert.model_dump())
        return True

    def get_state_snapshot(self) -> SystemStateSnapshot:
        return SystemStateSnapshot(
            esp32=self.latest_esp32,
            pi5=self.latest_pi5,
            latest_vision=self.latest_vision,
            hand_otp=self.get_otp_state(),
            active_thresholds={
                "temp_threshold_c": self.temp_threshold_c,
                "vibration_threshold_g": self.vibration_threshold_g,
                "light_low_threshold_pct": self.light_low_threshold_pct,
                "perishable_mode": self.perishable_mode,
                "fragile_mode": self.fragile_mode,
            },
            authorized_codes=sorted(self.authorized_codes),
            mqtt_connected=self.mqtt_connected,
            influx_connected=influx_store.connected,
            gemini_configured=ai_service.is_configured,
            line_configured=line_service.is_configured,
            topic_stats=dict(self.topic_stats),
            recent_alerts=list(self.recent_alerts),
            recent_visions=list(self.recent_visions),
        )


controller = SmartLockerController()
