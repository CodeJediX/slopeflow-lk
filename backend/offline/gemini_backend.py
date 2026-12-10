import json
import logging
from typing import Optional, Dict, Any
from backend.offline.model_backend import ModelBackend
from backend.app.schemas import VisionReading, AlertLevel
from backend.app.config import settings

logger = logging.getLogger(__name__)

class GeminiBackend(ModelBackend):
    def __init__(self, client=None):
        self.client = client

    async def analyze_gauge_frame(self, frame_bytes: bytes) -> VisionReading:
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return VisionReading(gauge_cm=None, confidence=0.0, notes="Gemini API key not set")

        prompt = (
            "Analyze this canal flood staff gauge. Respond strictly in JSON:\n"
            "{\"gauge_cm\": <number or null>, \"confidence\": <0.0-1.0>, \"debris_present\": <bool>, \"person_present\": <bool>, \"notes\": \"...\"}"
        )
        try:
            from google.genai import types
            res = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=[types.Part.from_bytes(data=frame_bytes, mime_type="image/jpeg"), prompt],
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)
            )
            raw = res.text.strip().replace("```json", "").replace("```", "").strip()
            d = json.loads(raw)
            return VisionReading(
                gauge_cm=d.get("gauge_cm"),
                confidence=float(d.get("confidence", 0.0)),
                debris_present=bool(d.get("debris_present", False)),
                person_present=bool(d.get("person_present", False)),
                notes=d.get("notes", "")
            )
        except Exception as e:
            logger.error(f"Gemini vision error: {e}")
            raise e

    async def assess_risk(self, water_level_cm: float, rate_of_rise: float) -> Dict[str, Any]:
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return {"escalate_to": None, "reason": "Gemini API key not set", "source_links": []}

        prompt = f"Water level: {water_level_cm}cm, rise rate: {rate_of_rise}cm/min. Evaluate flood risk and forecast."
        try:
            from google.genai import types
            res = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.2)
            )
            return {"escalate_to": None, "reason": res.text, "source_links": []}
        except Exception as e:
            logger.error(f"Gemini risk error: {e}")
            raise e

    async def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return "Gemini API key not set."
        from google.genai import types
        res = await self.client.aio.models.generate_content(
            model=settings.MODEL_FAST,
            contents=prompt,
            config=types.GenerateContentConfig(system_instruction=system_prompt, temperature=0.2)
        )
        return res.text
