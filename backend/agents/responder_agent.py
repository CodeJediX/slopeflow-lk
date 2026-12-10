import os
import json
import logging
from typing import List, Dict, Any
from backend.app.config import settings

logger = logging.getLogger(__name__)

class ResponderAgent:
    """
    Agent 4: Responder Agent
    Grounded with Google Maps / Local Registry to find the nearest shelter,
    hospital, and higher ground coordinates relative to the node's latitude/longitude.
    Supports shelters.json local override file.
    """
    def __init__(self, client=None):
        self.client = client
        self.shelters_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shelters.json")
        self.cached_shelters = self._load_local_shelters()

    def _load_local_shelters(self) -> List[Dict[str, Any]]:
        if os.path.exists(self.shelters_path):
            try:
                with open(self.shelters_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading shelters.json: {e}")
        return []

    async def get_nearest_safe_places(
        self,
        lat: float = settings.NODE_LAT,
        lng: float = settings.NODE_LNG
    ) -> List[Dict[str, Any]]:
        """
        Retrieves nearest emergency shelter, hospital, and high ground.
        Falls back to local vetted registry if Maps Grounding is unavailable or offline.
        """
        # If API key is not configured or offline, return local validated shelters
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return self.cached_shelters

        prompt = (
            f"You are an emergency disaster response coordinator for a flood event near GPS ({lat}, {lng}).\n"
            "Identify the 3 closest safe evacuation locations:\n"
            "1. An official community evacuation shelter\n"
            "2. The nearest government base hospital / clinic\n"
            "3. High ground or elevated place of safety\n"
            "Respond strictly in JSON array format:\n"
            "[\n"
            "  {\"name\": \"...\", \"type\": \"Shelter | Hospital | High Ground\", \"lat\": 0.0, \"lng\": 0.0, \"address\": \"...\", \"distance_km\": 0.0}\n"
            "]"
        )

        try:
            from google.genai import types
            # Use Maps Grounding tool
            maps_tool = types.Tool(google_maps=types.GoogleMaps())

            response = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[maps_tool],
                    temperature=0.1
                )
            )

            raw_text = response.text.strip()
            if "```json" in raw_text:
                raw_text = raw_text.split("```json")[1].split("```")[0]
            elif "```" in raw_text:
                raw_text = raw_text.split("```")[1].split("```")[0]

            data = json.loads(raw_text.strip())
            if isinstance(data, list) and len(data) > 0:
                return data
            return self.cached_shelters

        except Exception as e:
            logger.info(f"Maps grounding fallback to local registry ({e})")
            return self.cached_shelters
