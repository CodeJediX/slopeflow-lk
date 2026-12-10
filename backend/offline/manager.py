import logging
from backend.offline.model_backend import ModelBackend
from backend.offline.gemini_backend import GeminiBackend
from backend.offline.ollama_gemma_backend import OllamaGemmaBackend
from backend.app.schemas import VisionReading
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class HybridModelManager:
    """
    Manages active model backend.
    Switches automatically to OllamaGemmaBackend after 3 consecutive failures/timeouts,
    with a manual toggle for testing offline resilience.
    """
    def __init__(self, gemini_client=None):
        self.gemini_backend = GeminiBackend(gemini_client)
        self.gemma_backend = OllamaGemmaBackend()
        self.active_backend: ModelBackend = self.gemini_backend
        self.failure_count = 0
        self.is_forced_offline = False

    def set_forced_offline(self, offline: bool):
        self.is_forced_offline = offline
        if offline:
            self.active_backend = self.gemma_backend
            logger.info("System forced to OFFLINE mode (Ollama Gemma backend).")
        else:
            self.active_backend = self.gemini_backend
            self.failure_count = 0
            logger.info("System returned to ONLINE mode (Gemini backend).")

    async def analyze_gauge_frame(self, frame_bytes: bytes) -> VisionReading:
        if self.is_forced_offline:
            return await self.gemma_backend.analyze_gauge_frame(frame_bytes)

        try:
            res = await self.gemini_backend.analyze_gauge_frame(frame_bytes)
            self.failure_count = 0
            return res
        except Exception as e:
            self.failure_count += 1
            logger.warning(f"Gemini call failed (count: {self.failure_count}): {e}")
            if self.failure_count >= 3:
                logger.error("3 consecutive Gemini failures detected -> Auto-switching to Ollama Gemma!")
                self.active_backend = self.gemma_backend
            return await self.gemma_backend.analyze_gauge_frame(frame_bytes)

    async def assess_risk(self, water_level_cm: float, rate_of_rise: float) -> Dict[str, Any]:
        if self.is_forced_offline or self.failure_count >= 3:
            return await self.gemma_backend.assess_risk(water_level_cm, rate_of_rise)
        try:
            res = await self.gemini_backend.assess_risk(water_level_cm, rate_of_rise)
            self.failure_count = 0
            return res
        except Exception as e:
            self.failure_count += 1
            if self.failure_count >= 3:
                self.active_backend = self.gemma_backend
            return await self.gemma_backend.assess_risk(water_level_cm, rate_of_rise)

    async def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        if self.is_forced_offline or self.failure_count >= 3:
            return await self.gemma_backend.generate_text(prompt, system_prompt)
        try:
            return await self.gemini_backend.generate_text(prompt, system_prompt)
        except Exception:
            return await self.gemma_backend.generate_text(prompt, system_prompt)
