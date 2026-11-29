"""
LINE OA Messaging API Service (Push + Webhook Reply) for SCUTE Smart Locker
"""

import base64
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request

from .config import settings

logger = logging.getLogger(__name__)


class LineOAService:
    PUSH_URL = "https://api.line.me/v2/bot/message/push"
    REPLY_URL = "https://api.line.me/v2/bot/message/reply"

    def __init__(self) -> None:
        self._runtime_user_id: str = ""

    @property
    def target_user_id(self) -> str:
        return (settings.line_user_id or "").strip() or self._runtime_user_id

    def remember_user_id(self, user_id: str) -> None:
        if user_id and not self._runtime_user_id:
            self._runtime_user_id = user_id
            logger.info("[LINE OA] Learned user_id from webhook: %s", user_id)

    @property
    def is_configured(self) -> bool:
        token = (settings.line_channel_access_token or "").strip()
        return bool(token) and bool(self.target_user_id)

    def verify_signature(self, body: bytes, signature: str) -> bool:
        secret = (settings.line_channel_secret or "").strip()
        if not secret:
            return True
        digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
        expected = base64.b64encode(digest).decode("utf-8")
        return hmac.compare_digest(expected, signature or "")

    def _post(self, url: str, payload: dict) -> tuple[bool, str]:
        token = (settings.line_channel_access_token or "").strip()
        if not token:
            logger.info("[LINE OA MOCK] Token not configured. Payload: %s", payload)
            return False, "LINE_CHANNEL_ACCESS_TOKEN not configured"

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                if 200 <= resp.status < 300:
                    return True, "sent"
                return False, f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            logger.warning("[LINE OA] API error HTTP %d: %s", exc.code, err_body)
            return False, f"HTTP {exc.code}: {err_body[:120]}"
        except Exception as exc:
            logger.warning("[LINE OA] API exception: %s", exc)
            return False, str(exc)

    def push_text(self, text: str) -> tuple[bool, str]:
        uid = self.target_user_id
        if not uid:
            logger.info("[LINE OA MOCK] No LINE_USER_ID yet. Message:\n%s", text)
            return False, "LINE_USER_ID not configured (or send 1 message to the OA first)"
        return self._post(
            self.PUSH_URL,
            {"to": uid, "messages": [{"type": "text", "text": text}]},
        )

    def reply_text(self, reply_token: str, text: str) -> tuple[bool, str]:
        return self._post(
            self.REPLY_URL,
            {"replyToken": reply_token, "messages": [{"type": "text", "text": text}]},
        )

    def send_sealed_locked(self, has_parcel: bool, distance_cm: float) -> tuple[bool, str]:
        name = settings.project_name
        if has_parcel:
            msg = (
                f"🔒 ตอนนี้ {name} สถานะปิดล็อกเรียบร้อยแล้วครับ (ฝาปิดสนิท + แสงในตู้ < {int(settings.light_closed_threshold_pct)}%)\n"
                f"📦 ตรวจพบว่ามีของที่ต้องการเก็บอยู่ในกล่องแล้ว (ระยะ {distance_cm:.1f} cm)"
            )
        else:
            msg = (
                f"🔒 ตอนนี้ {name} สถานะปิดล็อกเรียบร้อยแล้วครับ (ฝาปิดสนิท + แสงในตู้ < {int(settings.light_closed_threshold_pct)}%)\n"
                f"📭 ตอนนี้ภายในกล่องยังว่างอยู่ครับ"
            )
        return self.push_text(msg)

    def send_vibration_alert(self, vibration_g: float) -> tuple[bool, str]:
        name = settings.project_name
        msg = (
            f"🚨 แจ้งเตือน {name}!\n"
            f"มีคนกำลังเคลื่อนย้ายหรือขยับกล่องเก็บของนะ (แรงสั่นสะเทือน {vibration_g:.2f}g เกินเกณฑ์ {settings.vibration_threshold_g:.2f}g) "
            f"รีบกลับมาเช็คด่วนเลยครับ!"
        )
        return self.push_text(msg)

    def send_otp(
        self,
        code: str,
        expire_minutes: int = 5,
        parcel_info: str = "",
        mode: str = "naruto",
        code_items: list[dict[str, str]] | None = None,
    ) -> tuple[bool, str]:
        name = settings.project_name
        extra = f"\n📦 รายละเอียด: {parcel_info}" if parcel_info else ""
        if mode == "naruto" and code_items:
            seq = " → ".join(f"{it['emoji']} {it['sign']}" for it in code_items)
            msg = (
                f"🥷 {name} — รหัสประสานอินรับของ (Naruto Jutsu OTP){extra}\n\n"
                f"รหัส 3 ท่า: 【 {seq} 】\n"
                f"⏱️ กรุณาทำท่าประสานอินหน้ากล้องทีละท่า (ค้าง ~1 วิ / เว้นจังหวะ 2.5 วิ) ภายใน {expire_minutes} นาทีเพื่อปลดล็อกตู้ครับ"
            )
        else:
            spaced = " ".join(list(code))
            msg = (
                f"🔐 {name} — รหัสภาษามือรับของ (Hand OTP Backup){extra}\n\n"
                f"รหัส 4 หลัก: 【 {spaced} 】\n"
                f"⏱️ กรุณาทำท่ามือ 0–9 หน้ากล้องทีละตัว (เว้นจังหวะตัวละ 2.5 วิ) ภายใน {expire_minutes} นาทีเพื่อปลดล็อกตู้ครับ"
            )
        return self.push_text(msg)

    def send_alert(self, title: str, message: str) -> tuple[bool, str]:
        return self.push_text(f"🚨 {settings.project_name} Alert\n{title}\n{message}")

    def send_pickup_success(self, code: str, mode: str = "naruto") -> tuple[bool, str]:
        name = settings.project_name
        label = f"คาถาประสานอิน {code}" if mode == "naruto" else f"รหัสภาษามือ {code}"
        return self.push_text(
            f"✅ ปลดล็อก {name} สำเร็จแล้วครับ!\n"
            f"ยืนยัน{label} ถูกต้อง (Servo เปิดไปที่ {settings.servo_unlock_angle}°)\n"
            f"เปิดฝาใส่/รับของแล้วปิดฝาได้เลย ระบบจะล็อกกลับ {settings.servo_lock_angle}° ให้อัตโนมัติครับ"
        )


line_service = LineOAService()
