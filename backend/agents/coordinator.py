import logging
import time
from typing import Optional, Dict, Any
from backend.app.schemas import FusedState, AlertLevel, VisionReading, TrilingualAlert
from backend.agents.gauge_vision_agent import GaugeVisionAgent
from backend.agents.risk_agent import RiskAgent
from backend.agents.responder_agent import ResponderAgent
from backend.agents.alert_composer_agent import AlertComposerAgent
from backend.rules.validator import SensorValidator
from backend.rules.safety_engine import SafetyRuleEngine
from backend.app.config import settings

logger = logging.getLogger(__name__)

class MultiAgentCoordinator:
    """
    Coordinates the Google AI Pipeline:
    1. Gauge Vision Agent (Gemini Flash): Reads printed staff gauge, checks debris/person.
    2. Validator (Deterministic Python): Fuses ultrasonic & vision, detects faults.
    3. Safety Rule Engine (Deterministic Python): Decides baseline safety floor alert level.
    4. Risk Agent (Gemini + Grounded Search): Assesses rainfall/catchment and may ESCALATE level.
    5. Responder Agent (Gemini + Grounded Maps): Identifies nearest shelters and hospitals.
    6. Alert Composer Agent (Gemini + TTS): Composes Sinhala, Tamil, English alerts with speech.
    """
    def __init__(self, client=None):
        self.client = client
        self.vision_agent = GaugeVisionAgent(client)
        self.risk_agent = RiskAgent(client)
        self.responder_agent = ResponderAgent(client)
        self.alert_composer = AlertComposerAgent(client)
        self.validator = SensorValidator()
        self.safety_engine = SafetyRuleEngine()

    async def run_full_pipeline(
        self,
        raw_ultrasonic_distance_cm: float,
        frame_bytes: Optional[bytes] = None,
        node_id: str = "node_01",
        is_simulated: bool = False
    ) -> Dict[str, Any]:
        start_time = time.time()

        # Step 1: Vision Reading if frame provided
        vision_reading = None
        if frame_bytes:
            vision_reading = await self.vision_agent.analyze_frame(frame_bytes)
            # Privacy check: If person present, immediately purge frame bytes from memory
            if vision_reading.person_present:
                frame_bytes = None
                logger.info("Privacy rule applied: person detected, frame purged from memory.")

        # Step 2: Validate and fuse readings
        fused_level, is_fault, fault_reason, source_used = self.validator.validate_and_fuse(
            raw_distance=raw_ultrasonic_distance_cm,
            vision_reading=vision_reading,
            sensor_height=settings.SENSOR_HEIGHT_CM
        )

        # Step 3: Deterministic baseline rule level
        base_level, rule_level, rate, tto = self.safety_engine.evaluate(
            water_level_cm=fused_level,
            current_time=time.time(),
            is_sensor_fault=is_fault
        )

        # Step 4: Risk Agent with Grounded Search
        risk_result = await self.risk_agent.assess_risk(
            current_level_cm=fused_level,
            rate_of_rise=rate,
            location_name=settings.NODE_LOCATION_NAME
        )

        # Enforce Safety Floor Rule: AI can escalate, NEVER demote
        effective_level = base_level
        ai_escalated = False
        if risk_result.get("escalate_to"):
            suggested = risk_result["escalate_to"]
            effective_level, _, _, _ = self.safety_engine.evaluate(
                water_level_cm=fused_level,
                current_time=time.time(),
                is_sensor_fault=is_fault,
                ai_suggested_level=suggested
            )
            if effective_level != rule_level:
                ai_escalated = True

        # Step 5: Responder Agent with Grounded Maps
        safe_places = await self.responder_agent.get_nearest_safe_places(
            lat=settings.NODE_LAT,
            lng=settings.NODE_LNG
        )

        # Step 6: Alert Composer with Trilingual Text & TTS
        sources = risk_result.get("source_links", [])
        alert = await self.alert_composer.compose_alert(
            level=effective_level,
            water_level_cm=fused_level,
            time_to_overflow_min=tto,
            safe_places=safe_places,
            sources=sources
        )

        # Step 7: Formulate Fused State
        beacon = "FAST" if effective_level == AlertLevel.RED else ("SLOW" if effective_level == AlertLevel.AMBER or is_fault else "OFF")
        buzzer = "FAST" if effective_level == AlertLevel.RED else ("SLOW" if effective_level == AlertLevel.AMBER else "OFF")

        state = FusedState(
            timestamp=time.time(),
            water_level_cm=round(fused_level, 2),
            rate_of_rise_cm_per_min=round(rate, 2),
            time_to_overflow_min=round(tto, 1) if tto is not None else None,
            alert_level=effective_level,
            rule_level=rule_level,
            ai_escalated=ai_escalated,
            sensor_fault=is_fault,
            fault_reason=fault_reason,
            active_source=source_used,
            raw_ultrasonic_distance_cm=raw_ultrasonic_distance_cm,
            raw_vision_gauge_cm=vision_reading.gauge_cm if vision_reading else None,
            beacon_state=beacon,
            buzzer_pattern=buzzer,
            is_simulated=is_simulated,
            offline_mode=False
        )

        elapsed = time.time() - start_time
        return {
            "state": state,
            "vision": vision_reading,
            "alert": alert,
            "safe_places": safe_places,
            "sources": sources,
            "latency_s": round(elapsed, 3)
        }
