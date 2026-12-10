from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from backend.app.schemas import VisionReading, AlertLevel

class ModelBackend(ABC):
    """
    Abstract interface for model inference.
    Implemented by:
    - GeminiBackend (Cloud API via google-genai)
    - OllamaGemmaBackend (Local edge inference via Ollama Gemma)
    """

    @abstractmethod
    async def analyze_gauge_frame(self, frame_bytes: bytes) -> VisionReading:
        pass

    @abstractmethod
    async def assess_risk(self, water_level_cm: float, rate_of_rise: float) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def generate_text(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        pass
