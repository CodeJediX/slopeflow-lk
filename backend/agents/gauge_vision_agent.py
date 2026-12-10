import base64
import json
import logging
from typing import Optional
from backend.app.schemas import VisionReading
from backend.app.config import settings

logger = logging.getLogger(__name__)

class GaugeVisionAgent:
    """
    Agent 1: Gauge Vision Agent
    Uses Gemini Vision (MODEL_FAST) to read a water gauge/staff gauge.
    Output schema:
    {
      "gauge_cm": float | null,
      "confidence": float (0.0 to 1.0),
      "debris_present": bool,
      "person_present": bool,
      "notes": string
    }
    Privacy rule:
    If person_present == True, frame buffer MUST be dropped immediately.
    """
    def __init__(self, client=None):
        self.client = client

    async def analyze_frame(self, frame_bytes: bytes) -> VisionReading:
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            # Return baseline reading if API key not yet set
            return VisionReading(
                gauge_cm=None,
                confidence=0.0,
                debris_present=False,
                person_present=False,
                notes="No Gemini API Key provided; optical gauge reading bypassed."
            )

        prompt = (
            "You are a computer vision hydrologist inspecting an image of a canal flood monitoring staff gauge.\n"
            "Analyze the image and provide a valid JSON object matching this schema:\n"
            "{\n"
            "  \"gauge_cm\": <number in centimeters where water level touches the printed staff gauge, or null if unreadable>,\n"
            "  \"confidence\": <number between 0.0 and 1.0 representing certainty>,\n"
            "  \"debris_present\": <true if floating branches, trash, or obstructions block the drain channel, else false>,\n"
            "  \"person_present\": <true if any human being, face, or limb is visible in the frame, else false>,\n"
            "  \"notes\": <brief description of water surface, lighting, and conditions>\n"
            "}\n"
            "Respond ONLY with the JSON object."
        )

        try:
            from google.genai import types
            response = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=[
                    types.Part.from_bytes(data=frame_bytes, mime_type="image/jpeg"),
                    prompt
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1
                )
            )

            raw_text = response.text.strip()
            # Clean possible markdown wrapping
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:]
            if raw_text.endswith("```"):
                raw_text = raw_text[:-3]
            data = json.loads(raw_text.strip())

            reading = VisionReading(
                gauge_cm=data.get("gauge_cm"),
                confidence=float(data.get("confidence", 0.0)),
                debris_present=bool(data.get("debris_present", False)),
                person_present=bool(data.get("person_present", False)),
                notes=data.get("notes", "")
            )
            return reading

        except Exception as e:
            logger.error(f"GaugeVisionAgent error: {e}")
            return VisionReading(
                gauge_cm=None,
                confidence=0.0,
                debris_present=False,
                person_present=False,
                notes=f"Vision analysis error: {str(e)}"
            )
