import os
import hashlib
import json
import logging
import time
from typing import Optional, Dict, Any, List
from backend.app.schemas import AlertLevel, TrilingualAlert
from backend.app.config import settings

logger = logging.getLogger(__name__)

AUDIO_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "audio")
os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)

class AlertComposerAgent:
    """
    Agent 5: Alert Composer & Voice Generator
    Composes emergency warning text in English, Sinhala, and Tamil.
    Non-negotiable requirements:
    1. Critical template skeleton (level, water height, estimated time to overflow, immediate action).
    2. Non-negotiable mandatory line:
       'Follow official Disaster Management Centre (DMC) and local authority instructions.'
    3. Gemini polishes the message and generates natural translations.
    4. Gemini TTS creates spoken audio files cached by sha256 hash.
    5. Fallback gracefully to verified template strings if LLM/TTS fails.
    """
    def __init__(self, client=None):
        self.client = client

    def _get_fallback_text(
        self,
        level: AlertLevel,
        water_level_cm: float,
        time_to_overflow_min: Optional[float],
        nearest_shelter: Optional[str] = "Wellampitiya Community Centre"
    ) -> Dict[str, str]:
        tto_str = f"Estimated overflow in {time_to_overflow_min:.0f} minutes." if time_to_overflow_min else "Monitor water levels."
        disclaimer_en = "Follow official Disaster Management Centre (DMC) and local authority instructions."
        disclaimer_si = "නිල ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) සහ පළාත් පාලන උපදෙස් පිළිපදින්න."
        disclaimer_ta = "அதிகாரப்பூர்வ அனர்த்த முகாமைத்துவ மத்திய நிலைய (DMC) மற்றும் உள்ளூராட்சி வழிமுறைகளைப் பின்பற்றவும்."

        if level == AlertLevel.RED:
            en = f"CRITICAL FLOOD ALERT (RED). Water level is {water_level_cm:.0f}cm. {tto_str} Evacuate immediately to {nearest_shelter}. {disclaimer_en}"
            si = f"අධි අවදානම් ගංවතුර අනතුරු ඇඟවීම (රතු). ජල මට්ටම සෙ.මී. {water_level_cm:.0f} කි. {nearest_shelter} වෙත වහාම ඉවත් වන්න. {disclaimer_si}"
            ta = f"அதிதீவிர வெள்ள அபாய எச்சரிக்கை (சிவப்பு). நீர் மட்டம் {water_level_cm:.0f}cm. உடனடியாக {nearest_shelter} நோக்கி வெளியேறவும். {disclaimer_ta}"
        elif level == AlertLevel.AMBER:
            en = f"FLOOD WATCH (AMBER). Water level is {water_level_cm:.0f}cm. {tto_str} Prepare for evacuation. Identify nearest high ground. {disclaimer_en}"
            si = f"විමසිලිමත් වීමේ ගංවතුර අනතුරු ඇඟවීම (කහ). ජල මට්ටම සෙ.මී. {water_level_cm:.0f} කි. ඉවත් වීමට සූදානම් වන්න. {disclaimer_si}"
            ta = f"வெள்ள அவதானிப்பு எச்சரிக்கை (மஞ்சள்). நீர் மட்டம் {water_level_cm:.0f}cm. வெளியேற்றத்திற்கு தயாராக இருங்கள். {disclaimer_ta}"
        else:
            en = f"NORMAL CONDITIONS (GREEN). Water level is {water_level_cm:.0f}cm within safe canal capacity. {disclaimer_en}"
            si = f"සාමාන්‍ය තත්ත්වය (කොළ). ජල මට්ටම සෙ.මී. {water_level_cm:.0f} කි. ඇළ මාර්ග ධාරිතාව තුළ පවතී. {disclaimer_si}"
            ta = f"இயல்பான நிலை (பச்சை). நீர் மட்டம் {water_level_cm:.0f}cm பாதுகாப்பான கொள்ளளவில் உள்ளது. {disclaimer_ta}"

        return {"en": en, "si": si, "ta": ta}

    async def compose_alert(
        self,
        level: AlertLevel,
        water_level_cm: float,
        time_to_overflow_min: Optional[float],
        safe_places: List[Dict[str, Any]],
        sources: List[Dict[str, str]]
    ) -> TrilingualAlert:
        shelter_name = safe_places[0]["name"] if safe_places else "nearest high ground shelter"
        fallbacks = self._get_fallback_text(level, water_level_cm, time_to_overflow_min, shelter_name)

        en_text = fallbacks["en"]
        si_text = fallbacks["si"]
        ta_text = fallbacks["ta"]

        if self.client and settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here":
            prompt = (
                f"You are an official early warning communications officer for Sri Lanka's Disaster Management Centre.\n"
                f"Format an emergency public warning for alert level {level.value}.\n"
                f"Current Water Level: {water_level_cm:.1f} cm.\n"
                f"Time to Overflow: {time_to_overflow_min:.0f} min.\n"
                f"Designated Shelter: {shelter_name}.\n"
                "Requirements:\n"
                "1. Output exact JSON with keys 'english', 'sinhala', 'tamil'.\n"
                "2. Each message MUST be concise (SMS length under 160 characters if possible).\n"
                "3. Each language MUST include: 'Follow official DMC and local authority instructions.'\n"
                "Respond ONLY with valid JSON."
            )
            try:
                from google.genai import types
                res = await self.client.aio.models.generate_content(
                    model=settings.MODEL_FAST,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.2
                    )
                )
                data = json.loads(res.text.strip())
                if "english" in data and "sinhala" in data and "tamil" in data:
                    en_text = data["english"]
                    si_text = data["sinhala"]
                    ta_text = data["tamil"]
            except Exception as e:
                logger.error(f"Alert polish error, using template: {e}")

        # Generate / cache audio with Gemini TTS
        en_audio = await self.generate_tts_audio(en_text, "en")
        si_audio = await self.generate_tts_audio(si_text, "si")
        ta_audio = await self.generate_tts_audio(ta_text, "ta")

        return TrilingualAlert(
            alert_level=level,
            english_text=en_text,
            sinhala_text=si_text,
            tamil_text=ta_text,
            english_audio_url=en_audio,
            sinhala_audio_url=si_audio,
            tamil_audio_url=ta_audio,
            sources=sources,
            generated_at=time.time()
        )

    async def generate_tts_audio(self, text: str, lang: str) -> Optional[str]:
        """
        Synthesizes speech using Gemini TTS (MODEL_TTS) and caches by text hash.
        """
        text_hash = hashlib.sha256(f"{lang}:{text}".encode("utf-8")).hexdigest()[:16]
        audio_filename = f"alert_{lang}_{text_hash}.wav"
        file_path = os.path.join(AUDIO_CACHE_DIR, audio_filename)
        rel_url = f"/api/audio/{audio_filename}"

        if os.path.exists(file_path):
            return rel_url

        if not self.client or not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_gemini_api_key_here":
            return None

        try:
            from google.genai import types
            response = await self.client.aio.models.generate_content(
                model=settings.MODEL_TTS,
                contents=text,
                config=types.GenerateContentConfig(
                    response_mime_type="audio/wav"
                )
            )
            # Find audio bytes
            audio_bytes = None
            if hasattr(response, "candidates") and response.candidates:
                for part in response.candidates[0].content.parts:
                    if hasattr(part, "inline_data") and part.inline_data:
                        audio_bytes = part.inline_data.data

            if audio_bytes:
                with open(file_path, "wb") as f:
                    f.write(audio_bytes)
                return rel_url
            return None
        except Exception as e:
            logger.warning(f"TTS generation bypassed ({e})")
            return None
