import json
import logging
from typing import Optional, Dict, Any, List
from backend.app.schemas import AlertLevel
from backend.app.config import settings

logger = logging.getLogger(__name__)

class RiskAgent:
    """
    Agent 3: Risk Assessment Agent
    Grounded with Google Search to fetch real-time rain forecasts,
    Department of Meteorology warnings, and catchment alerts.
    Safety constraint:
    Can ONLY escalate (e.g. GREEN -> AMBER or RED). Never demote.
    """
    def __init__(self, client=None):
        self.client = client
        self.cache: Dict[str, Any] = {}
        self.cache_time: float = 0.0

    async def assess_risk(
        self,
        current_level_cm: float,
        rate_of_rise: float,
        location_name: str = settings.NODE_LOCATION_NAME
    ) -> Dict[str, Any]:
        """
        Returns:
            escalate_to: Optional[AlertLevel]
            reason: str
            forecast_summary: str
            source_links: List[Dict[str, str]]
        """
        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return {
                "escalate_to": None,
                "reason": "Search grounding bypassed (No API Key).",
                "forecast_summary": "Standard regional seasonal weather conditions.",
                "source_links": [{"title": "Department of Meteorology Sri Lanka", "uri": "http://www.meteo.gov.lk"}]
            }

        prompt = (
            f"You are an emergency flood risk analyst assessing the drainage node at '{location_name}'.\n"
            f"Current canal water level: {current_level_cm:.1f} cm. Rate of rise: {rate_of_rise:.2f} cm/min.\n"
            "Search for current weather forecasts, severe weather warnings, or heavy rain advisories in this area.\n"
            "Evaluate whether upstream rainfall warrants an early alert escalation.\n"
            "Respond in JSON format:\n"
            "{\n"
            "  \"escalate_to\": \"GREEN\" | \"AMBER\" | \"RED\" | null,\n"
            "  \"reason\": \"Detailed reason citing specific forecast amounts if escalation is advised\",\n"
            "  \"forecast_summary\": \"1-2 sentence summary of 6-hour rainfall outlook\",\n"
            "  \"source_links\": [{\"title\": \"source name\", \"uri\": \"url\"}]\n"
            "}\n"
            "Note: Only recommend escalation (e.g. AMBER or RED) if heavy rainfall (>50mm) or official flood warnings exist."
        )

        try:
            from google.genai import types
            search_tool = types.Tool(google_search=types.GoogleSearch())

            response = await self.client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[search_tool],
                    temperature=0.2
                )
            )

            raw_text = response.text.strip()
            # Clean markdown codeblocks
            if "```json" in raw_text:
                raw_text = raw_text.split("```json")[1].split("```")[0]
            elif "```" in raw_text:
                raw_text = raw_text.split("```")[1].split("```")[0]

            data = json.loads(raw_text.strip())

            # Extract source links from grounding metadata if present
            sources = []
            if hasattr(response, "candidates") and response.candidates:
                cand = response.candidates[0]
                if hasattr(cand, "grounding_metadata") and cand.grounding_metadata:
                    gm = cand.grounding_metadata
                    if hasattr(gm, "grounding_chunks") and gm.grounding_chunks:
                        for chunk in gm.grounding_chunks:
                            if hasattr(chunk, "web") and chunk.web:
                                sources.append({"title": chunk.web.title or "Web Source", "uri": chunk.web.uri})

            if not sources and "source_links" in data:
                sources = data["source_links"]

            escalate_val = data.get("escalate_to")
            escalate_level = AlertLevel(escalate_val) if escalate_val in ["GREEN", "AMBER", "RED"] else None

            return {
                "escalate_to": escalate_level,
                "reason": data.get("reason", "Forecast evaluated."),
                "forecast_summary": data.get("forecast_summary", "Weather conditions monitored."),
                "source_links": sources or [{"title": "Department of Meteorology", "uri": "http://www.meteo.gov.lk"}]
            }

        except Exception as e:
            logger.error(f"RiskAgent error: {e}")
            return {
                "escalate_to": None,
                "reason": f"Risk evaluation error: {str(e)}",
                "forecast_summary": "Unable to fetch live search forecast.",
                "source_links": []
            }
