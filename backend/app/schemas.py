from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Dict, Any
from enum import Enum

class AlertLevel(str, Enum):
    GREEN = "GREEN"
    AMBER = "AMBER"
    RED = "RED"

class UltrasonicReading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(..., min_length=1, max_length=128, description="Unique node identifier")
    distance_cm: float = Field(..., ge=0.0, le=1000.0, description="Measured ultrasonic distance in cm")
    timestamp: Optional[float] = None
    is_simulated: bool = False

class VisionReading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gauge_cm: Optional[float] = Field(default=None, ge=0.0, le=500.0)
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    debris_present: bool = False
    person_present: bool = False
    notes: str = Field(default="", max_length=500)

class FusedState(BaseModel):
    timestamp: float
    water_level_cm: float
    rate_of_rise_cm_per_min: float
    time_to_overflow_min: Optional[float] = None
    alert_level: AlertLevel
    rule_level: AlertLevel
    ai_escalated: bool = False
    sensor_fault: bool = False
    fault_reason: Optional[str] = None
    active_source: str  # "ultrasonic", "vision", "fallback"
    raw_ultrasonic_distance_cm: Optional[float] = None
    raw_vision_gauge_cm: Optional[float] = None
    beacon_state: str = "OFF"  # "OFF", "SLOW", "FAST", "STEADY"
    buzzer_pattern: str = "OFF" # "OFF", "SLOW", "FAST"
    is_simulated: bool = False
    offline_mode: bool = False

class NodeCommandResponse(BaseModel):
    node_id: str
    beacon_state: str
    buzzer_pattern: str
    capture_frame: bool
    interval_s: int = 10
    red_threshold_cm: float

class SystemConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sensor_height_cm: Optional[float] = Field(default=None, ge=10.0, le=500.0)
    overflow_height_cm: Optional[float] = Field(default=None, ge=10.0, le=500.0)
    amber_ratio: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    red_ratio: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    node_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    node_lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    node_location_name: Optional[str] = Field(default=None, max_length=200)

class TrilingualAlert(BaseModel):
    alert_level: AlertLevel
    english_text: str
    sinhala_text: str
    tamil_text: str
    english_audio_url: Optional[str] = None
    sinhala_audio_url: Optional[str] = None
    tamil_audio_url: Optional[str] = None
    sources: List[Dict[str, str]] = []
    generated_at: float
    disclaimer: str = "Follow official Disaster Management Centre (DMC) and local authority instructions."
