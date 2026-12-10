import base64
import json
import logging
import httpx
from typing import Optional, Dict, Any
from backend.offline.model_backend import ModelBackend
from backend.app.schemas import VisionReading, AlertLevel
from backend.app.config import settings

logger = logging.getLogger(__name__)

class OllamaGemmaBackend(ModelBackend):
    """
    Offline local inference using Ollama with Gemma 4 / Gemma 2.
    Runs locally on http://localhost:11434.
    Supports vision/multimodal if multimodal model loaded, or local structured prompting.
    """
    def __init__(self, base_url: str = settings.OLLAMA_BASE_URL, model_name: str = settings.OLLAMA_GEMMA):
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name

    async def analyze_gauge_frame(self, frame_bytes: bytes) -> VisionReading:
        b64_image = base64.b64encode(frame_bytes).decode("utf-8")
        prompt = (
            "You are a hydrologist reading an edge flood staff gauge. Respond strictly in JSON format:\n"
            "{\"gauge_cm\": <estimated water level in cm, or null>, \"confidence\": <0.0-1.0>, \"debris_present\": false, \"person_present\": false, \"notes\": \"Edge Gemma local reading\"}"
        )
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "images": [b64_image],
            "format": "json",
            "stream": False
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(f"{self.base_url}/api/generate", json=payload)
                if res.status_code == 200:
                    data = res.json()
                    response_text = data.get("response", "{}")
                    parsed = json.loads(response_text)
                    return VisionReading(
                        gauge_cm=parsed.get("gauge_cm"),
                        confidence=float(parsed.get("confidence", 0.75)),
                        debris_present=bool(parsed.get("debris_present", False)),
                        person_present=bool(parsed.get("person_present", False)),
                        notes=f"Local Gemma ({self.model_name}): {parsed.get('notes', '')}"
                    )
        except Exception as e:
            logger.warning(f"Ollama local inference unavailable or failed: {e}")

        # Deterministic local edge fallback estimation if local model not running
        return VisionReading(
            gauge_cm=None,
            confidence=0.0,
            debris_present=False,
            person_present=False,
            notes="Local Gemma edge daemon unreachable; using deterministic rules."
        )

    async def assess_risk(self, water_level_cm: float, rate_of_rise: float) -> Dict[str, Any]:
        prompt = (
            f"Edge system alert: Water level is {water_level_cm} cm, rate of rise is {rate_of_rise} cm/min.\n"
            "Determine if extreme local escalation is required based strictly on rate of rise. Respond in JSON:\n"
            "{\"escalate_to\": \"RED\" | \"AMBER\" | null, \"reason\": \"Local edge safety assessment\"}"
        )
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "format": "json",
            "stream": False
        }
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.post(f"{self.base_url}/api/generate", json=payload)
                if res.status_code == 200:
                    data = res.json()
                    parsed = json.loads(data.get("response", "{}"))
                    esc = parsed.get("escalate_to")
                    level = AlertLevel(esc) if esc in ["GREEN", "AMBER", "RED"] else None
                    return {
                        "escalate_to": level,
                        "reason": f"Gemma Local: {parsed.get('reason', '')}",
                        "source_links": []
                    }
        except Exception as e:
            logger.debug(f"Ollama risk check failed: {e}")

        return {
            "escalate_to": None,
            "reason": "Offline edge rule engine active.",
            "source_links": []
        }

    async def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "system": system_prompt or "",
            "stream": False
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(f"{self.base_url}/api/generate", json=payload)
                if res.status_code == 200:
                    return res.json().get("response", "")
        except Exception as e:
            logger.error(f"Ollama text generation error: {e}")
        return "Offline mode active. Refer to deterministic emergency broadcasts."
