import os
import json
import logging
from typing import Dict, Any, List
from backend.app.config import settings

logger = logging.getLogger(__name__)

class SitrepReportAgent:
    """
    Feature 5: Automated Disaster Management Centre (DMC) Situation Report (SITREP) Generator
    Generates standardized, timestamped official disaster intelligence briefs formatted
    for Sri Lanka's DMC District Secretariat, Emergency Operations Centre, and Grama Niladhari.
    """
    def __init__(self, client=None):
        self.client = client

    async def generate_dmc_sitrep(
        self,
        node_id: str,
        location_name: str,
        alert_level: str,
        water_level_cm: float,
        rate_of_rise: float,
        time_to_overflow_min: float,
        safe_places: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        default_sitrep = {
            "sitrep_id": f"DMC-SITREP-{node_id}-20261206",
            "issuing_authority": "FloodSentinel Automated Early Warning Telemetry Network",
            "jurisdiction": f"District: Colombo | DS Division: Kolonnawa | Zone: {location_name}",
            "operational_condition": alert_level,
            "tactical_summary": (
                f"Canal water level stands at {water_level_cm:.1f} cm with an active rate of rise of {rate_of_rise:.2f} cm/min. "
                f"Estimated time to breach drainage embankment is {time_to_overflow_min:.0f} minutes. "
                f"Current designated muster point is {safe_places[0]['name'] if safe_places else 'Wellampitiya Community Centre'}."
            ),
            "priority_recommendations": [
                "Issue public warning siren if rate of rise exceeds 1.5 cm/min over two consecutive cycles.",
                "Mobilize Sri Lanka Navy / Disaster Relief Unit rubber dinghies to Kelani low-lying banks.",
                "Ensure emergency standby generators at Kolonnawa Base Hospital remain fueled and elevated."
            ],
            "official_disclaimer": "This automated telemetry SITREP complements official directives from the Disaster Management Centre (DMC) Sri Lanka."
        }

        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return default_sitrep

        prompt = (
            f"You are an Emergency Operations Officer drafting an official SITREP for Sri Lanka's Disaster Management Centre.\n"
            f"Sensor ID: {node_id}, Location: {location_name}, Alert Level: {alert_level}, Level: {water_level_cm}cm, "
            f"Rise: {rate_of_rise}cm/min, Time to Overflow: {time_to_overflow_min} mins.\n"
            "Format JSON with: sitrep_id, issuing_authority, jurisdiction, operational_condition, tactical_summary, priority_recommendations (list of 3 items), official_disclaimer."
        )

        try:
            from google.genai import types
            res = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1)
            )
            raw = res.text.strip().replace("```json", "").replace("```", "").strip()
            return json.loads(raw)
        except Exception as e:
            logger.info(f"SITREP fallback: {e}")
            return default_sitrep
