import os
import json
import logging
from typing import Dict, Any, List
from backend.app.config import settings

logger = logging.getLogger(__name__)

class ActionPlannerAgent:
    """
    Feature 3: Vulnerability-Adaptive Community Action Plan Generator
    Leverages Gemini reasoning to draft concrete, role-based disaster actions:
    1. Households & Caregivers (Elderly, infants, medicines, power cut preparation)
    2. Small Shop Owners & Businesses (Stock elevation, electrical breaker isolation)
    3. Municipal Drain Wardens (Culvert blockage clearance, sluice gate status)
    """
    def __init__(self, client=None):
        self.client = client

    async def generate_action_plan(
        self,
        alert_level: str = "AMBER",
        water_level_cm: float = 65.0,
        time_to_overflow_min: float = 45.0
    ) -> Dict[str, Any]:
        default_plans = {
            "households": [
                "Pack 72-hour waterproof emergency kit: National ID, prescriptions, baby formula, flashlights, power banks.",
                "Elevate household electronics and appliances at least 1 meter above floor level.",
                "Pre-identify elderly family members or mobility-impaired neighbors requiring early assistance."
            ],
            "merchants": [
                "Disconnect main distribution board breakers if water enters shop frontage.",
                "Move ground-level inventory (flour, grain, electrical stock) to upper shelving racks.",
                "Secure external signage and metal shutters against floating storm debris."
            ],
            "drain_wardens": [
                "Inspect downstream culvert grating at Avissawella Road for trapped palm fronds and plastic.",
                "Verify backup generator battery health for local storm drain pumping station.",
                "Log water level reading into DMC district reporting chain."
            ]
        }

        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return {
                "alert_level": alert_level,
                "urgency": "HIGH" if alert_level == "RED" else "MEDIUM",
                "target_lead_window_min": time_to_overflow_min,
                "role_based_actions": default_plans,
                "disclaimer": "Adhere strictly to official Sri Lanka Disaster Management Centre (DMC) instructions."
            }

        prompt = (
            f"You are a disaster community mobilization planner for Sri Lanka. Current alert: {alert_level}. "
            f"Canal water level is {water_level_cm:.0f}cm with estimated {time_to_overflow_min:.0f} mins to overflow.\n"
            "Generate actionable, bulleted checklists for three groups: 'households', 'merchants', and 'drain_wardens'.\n"
            "Keep each item concrete, realistic for Sri Lankan urban settings, and concise. Respond in JSON."
        )

        try:
            from google.genai import types
            res = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2)
            )
            raw = res.text.strip().replace("```json", "").replace("```", "").strip()
            data = json.loads(raw)
            return {
                "alert_level": alert_level,
                "urgency": "HIGH" if alert_level == "RED" else "MEDIUM",
                "target_lead_window_min": time_to_overflow_min,
                "role_based_actions": data.get("role_based_actions", default_plans),
                "disclaimer": "Adhere strictly to official Sri Lanka Disaster Management Centre (DMC) instructions."
            }
        except Exception as e:
            logger.info(f"Action plan fallback: {e}")
            return {
                "alert_level": alert_level,
                "urgency": "MEDIUM",
                "target_lead_window_min": time_to_overflow_min,
                "role_based_actions": default_plans,
                "disclaimer": "Adhere strictly to official Sri Lanka Disaster Management Centre (DMC) instructions."
            }
