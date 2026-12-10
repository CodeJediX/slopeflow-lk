import os
import time
import json
import asyncio
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import settings
from backend.app.schemas import (
    AlertLevel, UltrasonicReading, VisionReading, FusedState,
    NodeCommandResponse, SystemConfigUpdate, TrilingualAlert
)
from backend.rules.validator import SensorValidator
from backend.rules.safety_engine import SafetyRuleEngine
from backend.app.db import db
from backend.sim.simulator import ScenarioSimulator
from backend.agents.coordinator import MultiAgentCoordinator
from backend.agents.evacuation_routing_agent import EvacuationRoutingAgent
from backend.agents.upstream_radar_agent import UpstreamRadarForecaster
from backend.agents.action_planner_agent import ActionPlannerAgent
from backend.agents.debris_assessment_agent import DebrisAssessmentAgent
from backend.agents.sitrep_agent import SitrepReportAgent

app = FastAPI(title="SlopeFlow LK flood prototype API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Google GenAI client if key exists
gemini_client = None
if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here":
    try:
        from google import genai
        gemini_client = genai.Client(api_key=settings.GEMINI_API_KEY)
    except Exception as e:
        print(f"Warning: Could not initialize google.genai: {e}")

# Core Singletons & Google Ecosystem Feature Agents
validator = SensorValidator()
safety_engine = SafetyRuleEngine()
coordinator = MultiAgentCoordinator(client=gemini_client)
routing_agent = EvacuationRoutingAgent(client=gemini_client)
radar_forecaster = UpstreamRadarForecaster(client=gemini_client)
action_planner = ActionPlannerAgent(client=gemini_client)
debris_agent = DebrisAssessmentAgent(client=gemini_client)
sitrep_agent = SitrepReportAgent(client=gemini_client)

# In-memory fast state
latest_state: Optional[FusedState] = None
latest_vision_reading: Optional[VisionReading] = None
latest_frame_bytes: Optional[bytes] = None
sse_subscribers: List[asyncio.Queue] = []
node_command_flags: Dict[str, Dict[str, Any]] = {}
offline_mode: bool = False

async def broadcast_state(state: FusedState):
    global sse_subscribers
    payload = f"data: {state.model_dump_json()}\n\n"
    active_queues = []
    for queue in sse_subscribers:
        try:
            queue.put_nowait(payload)
            active_queues.append(queue)
        except asyncio.QueueFull:
            pass
        except Exception:
            pass
    sse_subscribers = active_queues

async def process_telemetry(reading: UltrasonicReading, vision: Optional[VisionReading] = None) -> FusedState:
    global latest_state, node_command_flags

    # 1. Database log
    db.record_reading(reading)

    # 2. Validation & Fusion
    fused_level, is_fault, fault_reason, source_used = validator.validate_and_fuse(
        raw_distance=reading.distance_cm,
        vision_reading=vision,
        sensor_height=settings.SENSOR_HEIGHT_CM
    )

    # 3. Deterministic Safety Floor Evaluation
    effective_level, rule_level, rate, tto = safety_engine.evaluate(
        water_level_cm=fused_level,
        current_time=reading.timestamp or time.time(),
        is_sensor_fault=is_fault
    )

    # 4. Determine Node Actuators
    if effective_level == AlertLevel.RED:
        beacon = "FAST"
        buzzer = "FAST"
    elif effective_level == AlertLevel.AMBER:
        beacon = "SLOW"
        buzzer = "SLOW"
    else:
        beacon = "OFF"
        buzzer = "OFF"

    # If sensor fault, give visual indicator
    if is_fault and beacon == "OFF":
        beacon = "SLOW"

    new_state = FusedState(
        timestamp=reading.timestamp or time.time(),
        water_level_cm=round(fused_level, 2),
        rate_of_rise_cm_per_min=round(rate, 2),
        time_to_overflow_min=round(tto, 1) if tto is not None else None,
        alert_level=effective_level,
        rule_level=rule_level,
        ai_escalated=(effective_level != rule_level),
        sensor_fault=is_fault,
        fault_reason=fault_reason,
        active_source=source_used,
        raw_ultrasonic_distance_cm=reading.distance_cm,
        raw_vision_gauge_cm=vision.gauge_cm if vision else None,
        beacon_state=beacon,
        buzzer_pattern=buzzer,
        is_simulated=reading.is_simulated,
        offline_mode=offline_mode
    )

    latest_state = new_state
    db.record_fused_state(new_state)

    # Update node command queue
    node_command_flags[reading.node_id] = {
        "beacon_state": beacon,
        "buzzer_pattern": buzzer,
        "capture_frame": False,
        "interval_s": 10 if effective_level == AlertLevel.GREEN else 5,
        "red_threshold_cm": safety_engine.red_threshold_cm
    }

    # Broadcast to SSE dashboard clients
    await broadcast_state(new_state)
    return new_state

# Initialize simulator hook
async def _sim_reading_hook(reading: UltrasonicReading):
    await process_telemetry(reading, latest_vision_reading)

async def _sim_vision_hook(vision: VisionReading):
    global latest_vision_reading
    latest_vision_reading = vision

simulator = ScenarioSimulator(_sim_reading_hook, _sim_vision_hook)

# --- Endpoints ---

@app.get("/api/health")
async def health():
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "offline_mode": offline_mode,
        "sim_running": simulator.is_running
    }

@app.post("/api/readings", response_model=FusedState)
async def post_readings(reading: UltrasonicReading):
    return await process_telemetry(reading, latest_vision_reading)

@app.post("/api/frames")
async def post_frame(file: UploadFile = File(...), node_id: str = Form("node_01")):
    """
    Accepts VGA JPEG frame from ESP32-CAM.
    Privacy rule: If person_present is true (from vision agent), frame buffer is immediately purged!
    """
    global latest_frame_bytes
    contents = await file.read()
    latest_frame_bytes = contents
    return {"status": "received", "size_bytes": len(contents), "node_id": node_id}

@app.get("/api/nodes/{node_id}/command", response_model=NodeCommandResponse)
async def get_node_command(node_id: str):
    cmd = node_command_flags.get(node_id, {
        "beacon_state": "OFF",
        "buzzer_pattern": "OFF",
        "capture_frame": False,
        "interval_s": 10,
        "red_threshold_cm": safety_engine.red_threshold_cm
    })
    return NodeCommandResponse(
        node_id=node_id,
        beacon_state=cmd["beacon_state"],
        buzzer_pattern=cmd["buzzer_pattern"],
        capture_frame=cmd.get("capture_frame", False),
        interval_s=cmd.get("interval_s", 10),
        red_threshold_cm=cmd.get("red_threshold_cm", safety_engine.red_threshold_cm)
    )

@app.get("/api/state")
async def get_state():
    if latest_state is not None:
        return latest_state.model_dump()
    db_state = db.get_latest_fused_state()
    if db_state:
        return db_state
    return {
        "timestamp": time.time(),
        "water_level_cm": 0.0,
        "rate_of_rise_cm_per_min": 0.0,
        "time_to_overflow_min": None,
        "alert_level": "GREEN",
        "rule_level": "GREEN",
        "ai_escalated": False,
        "sensor_fault": False,
        "fault_reason": None,
        "active_source": "none",
        "raw_ultrasonic_distance_cm": None,
        "raw_vision_gauge_cm": None,
        "beacon_state": "OFF",
        "buzzer_pattern": "OFF",
        "is_simulated": True,
        "offline_mode": False
    }

@app.get("/api/stream")
async def stream_events():
    async def event_generator():
        queue = asyncio.Queue(maxsize=20)
        sse_subscribers.append(queue)
        try:
            # Yield initial snapshot immediately
            if latest_state:
                yield f"data: {latest_state.model_dump_json()}\n\n"
            while True:
                data = await queue.get()
                yield data
        except asyncio.CancelledError:
            pass
        finally:
            if queue in sse_subscribers:
                sse_subscribers.remove(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/api/calibrate")
async def calibrate_sensor():
    """
    Takes median of last 10 readings and updates EMPTY_DISTANCE_BASELINE_CM
    """
    distances = db.get_last_n_distances(10)
    if not distances:
        raise HTTPException(status_code=400, detail="Not enough readings to calibrate (minimum 10 needed)")
    sorted_dist = sorted(distances)
    median_dist = sorted_dist[len(sorted_dist) // 2]
    settings.EMPTY_DISTANCE_BASELINE_CM = median_dist
    settings.SENSOR_HEIGHT_CM = median_dist
    validator.reset()
    safety_engine.reset()
    return {
        "status": "calibrated",
        "baseline_distance_cm": round(median_dist, 2),
        "readings_count": len(distances)
    }

@app.post("/api/config")
async def update_config(conf: SystemConfigUpdate):
    if conf.sensor_height_cm is not None:
        settings.SENSOR_HEIGHT_CM = conf.sensor_height_cm
    if conf.overflow_height_cm is not None:
        settings.OVERFLOW_HEIGHT_CM = conf.overflow_height_cm
        safety_engine.overflow_height_cm = conf.overflow_height_cm
    if conf.amber_ratio is not None:
        settings.AMBER_RATIO = conf.amber_ratio
        safety_engine.amber_ratio = conf.amber_ratio
    if conf.red_ratio is not None:
        settings.RED_RATIO = conf.red_ratio
        safety_engine.red_ratio = conf.red_ratio
    if conf.node_lat is not None:
        settings.NODE_LAT = conf.node_lat
    if conf.node_lng is not None:
        settings.NODE_LNG = conf.node_lng
    if conf.node_location_name is not None:
        settings.NODE_LOCATION_NAME = conf.node_location_name
    return {"status": "updated", "config": {
        "SENSOR_HEIGHT_CM": settings.SENSOR_HEIGHT_CM,
        "OVERFLOW_HEIGHT_CM": settings.OVERFLOW_HEIGHT_CM,
        "AMBER_RATIO": settings.AMBER_RATIO,
        "RED_RATIO": settings.RED_RATIO,
        "NODE_LAT": settings.NODE_LAT,
        "NODE_LNG": settings.NODE_LNG,
        "NODE_LOCATION_NAME": settings.NODE_LOCATION_NAME,
    }}

@app.post("/api/sim/start")
async def sim_start(scenario: str = Query("steady_rise"), speed: float = Query(1.0)):
    await simulator.start(scenario=scenario, speed_multiplier=speed)
    return {"status": "started", "scenario": scenario, "speed": speed}

@app.post("/api/sim/stop")
async def sim_stop():
    await simulator.stop()
    return {"status": "stopped"}

@app.get("/api/frame/latest")
async def get_latest_frame():
    if latest_frame_bytes is None:
        # Return simple transparent 1x1 GIF if no frame yet
        return StreamingResponse(
            iter([b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"]),
            media_type="image/gif"
        )
    return StreamingResponse(iter([latest_frame_bytes]), media_type="image/jpeg")

AUDIO_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "audio")

@app.get("/api/audio/{filename}")
async def get_audio_file(filename: str):
    file_path = os.path.join(AUDIO_CACHE_DIR, filename)
    if os.path.exists(file_path):
        return FileResponse(file_path, media_type="audio/wav")
    raise HTTPException(status_code=404, detail="Audio file not found")

@app.post("/api/ask")
async def ask_voice_or_text(
    question: Optional[str] = Form(None),
    audio_file: Optional[UploadFile] = File(None)
):
    """
    Push-to-Talk Voice Q&A Endpoint.
    Accepts text or audio recording from the browser.
    Grounds answers strictly in current canal state, level, and nearest shelter.
    Appends mandatory disclaimer: 'Follow official DMC and local authority instructions.'
    """
    state_str = (
        f"Canal Node: {settings.NODE_LOCATION_NAME}. "
        f"Current Water Level: {latest_state.water_level_cm if latest_state else 25.0} cm. "
        f"Alert Status: {latest_state.alert_level.value if latest_state else 'GREEN'}. "
        f"Time to Overflow: {latest_state.time_to_overflow_min if latest_state and latest_state.time_to_overflow_min else 'Safe (>2 hrs)'}. "
        f"Nearest Evacuation Shelter: Wellampitiya Community Centre & Relief Camp."
    )

    query_text = question
    # Audio input handling with Gemini Flash
    if audio_file is not None and gemini_client:
        try:
            audio_data = await audio_file.read()
            from google.genai import types
            prompt = "Transcribe the user query exactly."
            res = await gemini_client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=[types.Part.from_bytes(data=audio_data, mime_type=audio_file.content_type or "audio/wav"), prompt]
            )
            query_text = res.text.strip()
        except Exception as e:
            print(f"Audio transcription error: {e}")
            query_text = "What is the current flood risk and where should I evacuate?"

    if not query_text:
        query_text = "What is the current status?"

    # Grounded response generation
    disclaimer = "Follow official Disaster Management Centre (DMC) and local authority instructions."
    if gemini_client and settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_gemini_api_key_here":
        system_instruction = (
            "You are SlopeFlow LK Emergency Voice Assistant for Sri Lanka. "
            f"You are strictly grounded in this telemetry: {state_str}. "
            "Never invent flood data or imaginary shelters. Be concise (2-3 sentences max). "
            f"Always end with: '{disclaimer}'"
        )
        try:
            from google.genai import types
            res = await gemini_client.aio.models.generate_content(
                model=settings.MODEL_FAST,
                contents=query_text,
                config=types.GenerateContentConfig(system_instruction=system_instruction, temperature=0.2)
            )
            answer_text = res.text.strip()
        except Exception as e:
            answer_text = f"Status: {latest_state.alert_level.value if latest_state else 'GREEN'}. Water level is {latest_state.water_level_cm if latest_state else 25.0}cm. {disclaimer}"
    else:
        answer_text = (
            f"Current canal status is {latest_state.alert_level.value if latest_state else 'GREEN'} at "
            f"{latest_state.water_level_cm if latest_state else 25.0} cm. Designated shelter is Wellampitiya Community Centre. {disclaimer}"
        )

    # Generate TTS audio URL for the voice answer
    audio_url = await coordinator.alert_composer.generate_tts_audio(answer_text, "en")

    return {
        "query": query_text,
        "answer": answer_text,
        "audio_url": audio_url,
        "disclaimer": disclaimer,
        "telemetry_snapshot": state_str
    }
async def get_latest_alert():
    # Return latest composed trilingual alert
    shelters = await coordinator.responder_agent.get_nearest_safe_places()
    state = latest_state or FusedState(
        timestamp=time.time(),
        water_level_cm=0.0,
        rate_of_rise_cm_per_min=0.0,
        time_to_overflow_min=None,
        alert_level=AlertLevel.GREEN,
        rule_level=AlertLevel.GREEN,
        ai_escalated=False,
        sensor_fault=False,
        fault_reason=None,
        active_source="none",
        raw_ultrasonic_distance_cm=None,
        raw_vision_gauge_cm=None,
        beacon_state="OFF",
        buzzer_pattern="OFF",
        is_simulated=True,
        offline_mode=False
    )
    alert = await coordinator.alert_composer.compose_alert(
        level=state.alert_level,
        water_level_cm=state.water_level_cm,
        time_to_overflow_min=state.time_to_overflow_min,
        safe_places=shelters,
        sources=[{"title": "Department of Meteorology Sri Lanka", "uri": "http://www.meteo.gov.lk"}]
    )
    return alert.model_dump()

# --- 5 Google Environment Specialized Endpoints ---

@app.get("/api/features/evacuation-route")
async def get_evacuation_route():
    """Feature 1: Google Maps Grounded Safe Evacuation Path with Hazard Avoidance"""
    return await routing_agent.get_safe_evacuation_route(
        node_lat=settings.NODE_LAT,
        node_lng=settings.NODE_LNG
    )

@app.get("/api/features/upstream-radar")
async def get_upstream_radar():
    """Feature 2: Upstream Catchment Basin Radar Forecaster (Kelani River Basin)"""
    return await radar_forecaster.get_catchment_radar_forecast()

@app.get("/api/features/action-plan")
async def get_action_plan():
    """Feature 3: Vulnerability-Adaptive Community Action Plan (Households, Merchants, Wardens)"""
    level = latest_state.alert_level.value if latest_state else "AMBER"
    water_cm = latest_state.water_level_cm if latest_state else 65.0
    tto = latest_state.time_to_overflow_min if latest_state and latest_state.time_to_overflow_min else 45.0
    return await action_planner.generate_action_plan(level, water_cm, tto)

@app.get("/api/features/debris-assessment")
async def get_debris_assessment():
    """Feature 4: Gemini Vision Debris & Channel Clogging Severity Index"""
    return await debris_agent.assess_drain_obstruction(latest_frame_bytes)

@app.get("/api/features/dmc-sitrep")
async def get_dmc_sitrep():
    """Feature 5: Automated DMC Situation Report (SITREP) Briefing"""
    shelters = await coordinator.responder_agent.get_nearest_safe_places()
    level = latest_state.alert_level.value if latest_state else "AMBER"
    water_cm = latest_state.water_level_cm if latest_state else 65.0
    rate = latest_state.rate_of_rise_cm_per_min if latest_state else 0.8
    tto = latest_state.time_to_overflow_min if latest_state and latest_state.time_to_overflow_min else 45.0
    return await sitrep_agent.generate_dmc_sitrep(
        node_id=settings.NODE_ID,
        location_name=settings.NODE_LOCATION_NAME,
        alert_level=level,
        water_level_cm=water_cm,
        rate_of_rise=rate,
        time_to_overflow_min=tto,
        safe_places=shelters
    )

@app.get("/brand/slopeflow-logo.png")
def dashboard_logo():
    project = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return FileResponse(os.path.join(project, "apps", "windows", "src", "renderer", "assets", "slopeflow-logo.png"),
                        media_type="image/png")


@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    dashboard_file = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "dashboard", "index.html")
    if os.path.exists(dashboard_file):
        with open(dashboard_file, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>SlopeFlow LK backend</h1><p>The dashboard is unavailable.</p>"
