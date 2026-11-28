import io
import json
import logging
import re
from typing import Optional

from PIL import Image

from .config import settings
from .models import AIParcelAnalysis

logger = logging.getLogger(__name__)


class GeminiAIService:
    def __init__(self) -> None:
        self._client = None

    @property
    def is_configured(self) -> bool:
        key = (settings.gemini_api_key or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"

    def _get_client(self):
        if self._client is None and self.is_configured:
            from google import genai

            self._client = genai.Client(api_key=settings.gemini_api_key.strip())
        return self._client

    def _heuristic_fallback(
        self,
        qr_data: Optional[str],
        ocr_text: Optional[str],
        event_type: str,
    ) -> AIParcelAnalysis:
        combined = f"{qr_data or ''} {ocr_text or ''}".upper()
        fragile = any(w in combined for w in ["FRAGILE", "GLASS", "HANDLE WITH CARE", "แตกง่าย"])
        perishable = any(w in combined for w in ["PERISHABLE", "FRESH", "FOOD", "COLD", "CHILL", "อาหาร", "ของสด"])

        courier = None
        for name in ["KERRY", "FLASH", "J&T", "THAIPOST", "DHL", "SHOPEE", "LAZADA", "EMS"]:
            if name in combined:
                courier = name
                break

        tracking = qr_data
        if not tracking and ocr_text:
            match = re.search(r"\b([A-Z]{2,4}[-]?[0-9A-Z]{4,14})\b", combined)
            if match:
                tracking = match.group(1)

        if event_type == "tamper_snapshot":
            summary = "Tamper event captured. Configure GEMINI_API_KEY for full multimodal scene assessment."
        else:
            flags = []
            if fragile:
                flags.append("FRAGILE")
            if perishable:
                flags.append("PERISHABLE")
            flag_str = f" Flags: {', '.join(flags)}." if flags else ""
            summary = f"Parsed label locally (fallback). Tracking={tracking or 'N/A'}, Courier={courier or 'Unknown'}.{flag_str}"

        return AIParcelAnalysis(
            provider="gemini-fallback",
            model="local-heuristic",
            tracking_id=tracking,
            courier=courier,
            recipient=None,
            fragile=fragile,
            perishable=perishable,
            condition="intact",
            summary=summary,
            raw_used_fallback=True,
        )

    def analyze_vision_event(
        self,
        image_bytes: Optional[bytes],
        qr_data: Optional[str],
        ocr_text: Optional[str],
        event_type: str = "scan",
    ) -> AIParcelAnalysis:
        if not self.is_configured:
            return self._heuristic_fallback(qr_data, ocr_text, event_type)

        try:
            client = self._get_client()
            if event_type == "tamper_snapshot":
                prompt = (
                    "You are an AI security analyst for a Smart Parcel Locker. "
                    "A vibration/tamper sensor triggered this camera snapshot. "
                    "Respond ONLY with valid JSON matching this schema:\n"
                    '{"tracking_id": null, "courier": null, "recipient": null, '
                    '"fragile": false, "perishable": false, '
                    '"condition": "suspicious|clear|unknown", '
                    '"summary": "1-2 concise sentences describing what is visible and security risk"}'
                )
            else:
                prompt = (
                    "You are an AI vision assistant for a Smart Parcel Locker. "
                    f"Local OpenCV/OCR extracted QR='{qr_data or ''}' and OCR='{ocr_text or ''}'. "
                    "Inspect the parcel/shipping label image (if provided) and extracted text. "
                    "Respond ONLY with valid JSON matching this schema:\n"
                    '{"tracking_id": "string or null", "courier": "string or null", '
                    '"recipient": "string or null", "fragile": true/false, '
                    '"perishable": true/false, "condition": "intact|damaged|wet|unknown", '
                    '"summary": "1-2 concise sentences summarizing the parcel and handling advice"}'
                )

            contents = [prompt]
            if image_bytes:
                img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                contents.append(img)

            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
            )
            raw_text = (response.text or "").strip()
            # Strip markdown code fences if present
            if raw_text.startswith("```"):
                raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                raw_text = re.sub(r"\s*```$", "", raw_text)

            parsed = json.loads(raw_text)
            return AIParcelAnalysis(
                provider="google-gemini",
                model=settings.gemini_model,
                tracking_id=parsed.get("tracking_id") or qr_data,
                courier=parsed.get("courier"),
                recipient=parsed.get("recipient"),
                fragile=bool(parsed.get("fragile", False)),
                perishable=bool(parsed.get("perishable", False)),
                condition=str(parsed.get("condition") or "intact"),
                summary=str(parsed.get("summary") or "Analyzed by Gemini Vision AI."),
                raw_used_fallback=False,
            )
        except Exception as exc:
            logger.warning("Gemini API call failed, using fallback: %s", exc)
            fb = self._heuristic_fallback(qr_data, ocr_text, event_type)
            fb.summary = f"{fb.summary} (Gemini error: {type(exc).__name__})"
            return fb


ai_service = GeminiAIService()
