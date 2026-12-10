import os
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    GEMINI_API_KEY: str = Field(default="")
    MODEL_FAST: str = Field(default="gemini-2.5-flash")
    MODEL_LIVE: str = Field(default="gemini-2.0-flash-exp")
    MODEL_TTS: str = Field(default="gemini-2.5-flash-tts")
    OLLAMA_GEMMA: str = Field(default="gemma2:2b")
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434")
    GOOGLE_MAPS_API_KEY: str = Field(default="")

    NODE_ID: str = Field(default="node_01")
    SENSOR_HEIGHT_CM: float = Field(default=100.0)
    EMPTY_DISTANCE_BASELINE_CM: float = Field(default=100.0)
    OVERFLOW_HEIGHT_CM: float = Field(default=100.0)

    AMBER_RATIO: float = Field(default=0.60)
    RED_RATIO: float = Field(default=0.80)
    HYSTERESIS_CM: float = Field(default=2.0)
    TIME_TO_OVERFLOW_RED_MIN: float = Field(default=10.0)
    TIME_TO_OVERFLOW_AMBER_MIN: float = Field(default=30.0)

    FAULT_MIN_DISTANCE_CM: float = Field(default=2.0)
    FAULT_MAX_DISTANCE_CM: float = Field(default=400.0)
    FAULT_MAX_JUMP_CM: float = Field(default=15.0)
    FAULT_FUSION_MISMATCH_MAX_CM: float = Field(default=3.0)
    VISION_MIN_CONFIDENCE: float = Field(default=0.70)

    NODE_LAT: float = Field(default=6.9535)
    NODE_LNG: float = Field(default=79.8821)
    NODE_LOCATION_NAME: str = Field(default="Kelani River Basin, Wellampitiya")

    HOST: str = Field(default="0.0.0.0")
    PORT: int = Field(default=8000)
    DEBUG: bool = Field(default=True)

    class Config:
        env_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"

settings = Settings()
