from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
import asyncio
import html
import json
import mimetypes
import os
import re
import secrets
import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.agents import pilot_advisory
from backend.app.officer_google import GoogleOfficer
from backend.app.pilot_push import build_sender, deliver
from backend.app.pilot_reports import collect as collect_report
from backend.app.pilot_schemas import (Connectivity, DeviceID, Dispatch, FloodTelemetry, Heartbeat,
                                       LandslideTelemetry, ManualTownAlert, Preview, Profile, PushToken, Simulation, TranslateBroadcast)
from backend.app.pilot_store import PilotStore
from backend.rules.pilot import classify, validate_provisioned_rules
from backend.sim.gauge_frame import render_gauge
from backend.sim.pilot import STATES


ROOT = Path(__file__).resolve().parents[2]
HOST_UI = ROOT / "apps" / "windows" / "src" / "renderer"


def create_app(db_path=None, demo=None, host_key=None, device_keys=None, provisioned_nodes=None):
    hosted = os.getenv("FLOODSENTINEL_HOSTED") == "1"
    if demo is None:
        demo = os.getenv("FLOODSENTINEL_MODE", "demo") == "demo"
    officer_google = GoogleOfficer.from_env(
        allow_visitors=demo and os.getenv("SLOPEFLOW_GOOGLE_DEMO_VISITORS") == "1"
    )
    if host_key is None:
        host_key = os.getenv("FLOODSENTINEL_HOST_KEY", "floodsentinel-demo" if demo else "")
    db_path = db_path or os.getenv("FLOODSENTINEL_DB_PATH")
    if hosted:
        if not officer_google and (len(host_key) < 24 or host_key == "floodsentinel-demo"):
            raise ValueError("Set a dedicated officer key for the hosted deployment")
        if not db_path or not Path(db_path).is_absolute():
            raise ValueError("Set an absolute persistent database path for the hosted deployment")
    if device_keys is None:
        device_keys = json.loads(os.getenv("FLOODSENTINEL_DEVICE_KEYS", "{}"))
    if provisioned_nodes is None:
        catalog = os.getenv("FLOODSENTINEL_NODE_FILE")
        provisioned_nodes = json.loads(Path(catalog).read_text(encoding="utf-8")) if catalog else []
    if not demo:
        if not officer_google and (len(host_key) < 24 or host_key == "floodsentinel-demo"):
            raise ValueError("Set a dedicated FLOODSENTINEL_HOST_KEY for live mode")
        if not provisioned_nodes:
            raise ValueError("Configure a provisioned node catalog for live mode")
        for node in provisioned_nodes:
            validate_provisioned_rules(node)
            if len(device_keys.get(node["device_id"], "")) < 24:
                raise ValueError(f"Set a distinct device key for {node['device_id']}")
        if len(set(device_keys.values()) | {host_key}) != len(device_keys) + 1:
            raise ValueError("Use separate credentials for each live device and the host")
    default_db = ROOT / "data" / ("pilot-demo.sqlite3" if demo else "pilot-live.sqlite3")
    store = PilotStore(db_path or default_db, demo, provisioned_nodes,
                       journal_mode=os.getenv("FLOODSENTINEL_SQLITE_JOURNAL", "WAL"))
    maps_key = os.getenv("GOOGLE_MAPS_API_KEY", "")
    snapshots = frozenset(os.getenv("FLOODSENTINEL_SNAPSHOT_HOSTS", "").split())
    sender = build_sender()

    @asynccontextmanager
    async def lifespan(_app):
        worker = asyncio.create_task(deliver(store, sender)) if sender else None
        try:
            yield
        finally:
            if worker:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker

    app = FastAPI(title="SlopeFlow LK dual-hazard API", version="2.2.0", lifespan=lifespan)
    app.state.store = store

    @app.middleware("http")
    async def prevent_api_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(LookupError)
    async def not_found(_request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(ValueError)
    async def conflict(_request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    def bearer(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "A bearer credential is required")
        return authorization[7:]

    def host(request: Request, authorization: str | None = Header(default=None)):
        if officer_google:
            return officer_google.require(store, request)
        token = bearer(authorization)
        if not secrets.compare_digest(token.encode(), host_key.encode()):
            raise HTTPException(403, "Invalid officer credential")
        return "officer"

    def officer(role: str = Depends(host)):
        if role != "officer":
            raise HTTPException(403, "This action is available to approved officers")

    def citizen(token: str = Depends(bearer)):
        if not re.fullmatch(r"[a-f0-9]{64}", token):
            raise HTTPException(401, "Invalid installation credential")
        return token

    def require_device(device_id, token):
        expected = device_keys.get(device_id)
        if not expected or not secrets.compare_digest(token.encode(), expected.encode()):
            raise HTTPException(403, "Invalid device credential")

    def require_drill():
        if not demo:
            raise HTTPException(403, "Simulation is available in demo mode")

    def accept(body, hazard, token):
        require_device(body.device_id, token)
        fields = body.model_dump(exclude={"device_id", "event_id"})
        if demo:
            raise HTTPException(409, "Apply fixtures through the simulation API in demo mode")
        snapshot = fields.get("camera_snapshot_url")
        if snapshot and urlsplit(snapshot).hostname not in snapshots:
            raise HTTPException(422, "Snapshot host is outside the configured allowlist")
        return store.record(body.device_id, hazard, body.event_id, fields, classify)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "mode": "demo" if demo else "live", "firebase_push": bool(sender), "hosted": hosted,
                "officer_auth": "google" if officer_google else "key",
                "google_demo_access": bool(officer_google and officer_google.allow_visitors)}

    @app.get("/api/auth/google/start")
    def google_start(page: Literal["operations", "reports"] = "operations"):
        if not officer_google:
            raise HTTPException(404, "Google officer sign-in is not enabled")
        return officer_google.start(store, page == "reports")

    @app.get("/api/auth/google/callback")
    def google_callback(request: Request, state: str = Query(default="", max_length=256),
                        code: str = Query(default="", max_length=4096)):
        if not officer_google:
            raise HTTPException(404, "Google officer sign-in is not enabled")
        return officer_google.finish(store, request, state, code)

    @app.post("/api/auth/signout")
    def signout(request: Request):
        if not officer_google:
            raise HTTPException(404, "Google officer sign-in is not enabled")
        return officer_google.signout(store, request)

    @app.get("/api/host/config")
    def host_config(role: str = Depends(host)):
        return {"mode": "demo" if demo else "live", "google_maps": bool(maps_key),
                "live_briefing": bool(demo and os.getenv("FLOODSENTINEL_LIVE_MODEL")), "role": role}

    @app.get("/api/host/technology", dependencies=[Depends(host)])
    def technology_status():
        try:
            with store.connect() as db:
                sensor_count = db.execute(
                    "SELECT COUNT(*) FROM sensor_nodes WHERE simulated=?", (demo,)
                ).fetchone()[0]
        except sqlite3.Error:
            sensor_count = None
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        gemini = bool(gemini_key and gemini_key != "your_gemini_api_key_here")
        adk_key = os.getenv("GOOGLE_API_KEY", "").strip()
        return {
            "sensor_count": sensor_count,
            "mode": "demo" if demo else "live",
            "google": {
                "gemini": gemini,
                "vertex": bool(os.getenv("FLOODSENTINEL_VERTEX_PROJECT")),
                "gemini_live": bool(demo and gemini and os.getenv("FLOODSENTINEL_LIVE_MODEL")),
                "gemma": pilot_advisory.gemma_configured(),
                "adk": (os.getenv("FLOODSENTINEL_DRAFT_ENGINE") == "adk" and
                        (pilot_advisory.gemma_configured() or bool(adk_key and adk_key != "your_gemini_api_key_here"))),
                "firebase": bool(sender),
                "maps": bool(maps_key),
            },
        }

    @app.post("/api/telemetry/flood")
    def flood(body: FloodTelemetry, token: str = Depends(bearer)):
        return accept(body, "FLOOD", token)

    @app.post("/api/telemetry/landslide")
    def landslide(body: LandslideTelemetry, token: str = Depends(bearer)):
        return accept(body, "LANDSLIDE", token)

    @app.post("/api/devices/heartbeat")
    def heartbeat(body: Heartbeat, token: str = Depends(bearer)):
        require_device(body.device_id, token)
        return store.heartbeat(body.device_id)

    @app.get("/api/devices", dependencies=[Depends(host)])
    def devices():
        return store.nodes()

    @app.get("/api/devices/{device_id}/telemetry", dependencies=[Depends(host)])
    def telemetry(device_id: DeviceID, limit: int = Query(default=20, ge=1, le=100)):
        return store.telemetry(device_id, limit)

    @app.get("/api/host/report", dependencies=[Depends(host)])
    def report(scope: Literal["full", "flood", "landslide", "quality"] = "full",
               days: Literal["1", "7", "30"] = "30"):
        return collect_report(store, scope, int(days))

    def demo_frame(device_id):
        state = store.telemetry(device_id, 1)
        if not demo or state["node"]["hazard_type"] != "FLOOD":
            raise HTTPException(404, "No demo snapshot is available for this device")
        return render_gauge(state["telemetry"][0]["water_level_cm"] if state["telemetry"] else 28)

    @app.get("/api/devices/{device_id}/snapshot", dependencies=[Depends(host)])
    def snapshot(device_id: DeviceID):
        return Response(demo_frame(device_id), media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/devices/{device_id}/gauge-analysis", dependencies=[Depends(officer)])
    async def gauge(device_id: DeviceID):
        frame = await asyncio.to_thread(demo_frame, device_id)
        result = await pilot_advisory.inspect_gauge(frame)
        if not result:
            raise HTTPException(503, "Configure a Gemini API key or a local Gemma server for gauge analysis")
        return result

    @app.get("/api/warnings", dependencies=[Depends(host)])
    def warnings():
        return store.warnings()

    @app.post("/api/devices/{device_id}/briefing", dependencies=[Depends(officer)])
    async def briefing(device_id: DeviceID):
        require_drill()
        state = await asyncio.to_thread(store.telemetry, device_id, 1)
        context = {key: state["node"][key] for key in ("name", "town", "district", "hazard_type", "risk_state")}
        if state["telemetry"]:
            sample = state["telemetry"][0]
            context["reading"] = {key: sample[key] for key in ("water_level_cm", "threshold_pct", "tilt_delta_deg")
                                  if sample[key] is not None}
        result = await pilot_advisory.read_drill_briefing(context)
        if not result:
            raise HTTPException(503, "Gemini Live is unavailable. Verify the Gemini credential, model, and optional SDK.")
        return result

    @app.get("/api/host/stream", dependencies=[Depends(host)])
    async def stream(request: Request):
        async def snapshots_for_host():
            prior = None
            while not await request.is_disconnected():
                snapshot = await asyncio.to_thread(lambda: {"nodes": store.nodes(), "warnings": store.warnings()})
                data = json.dumps(snapshot)
                if prior != data:
                    yield f"data: {data}\n\n"
                    prior = data
                else:
                    yield ": heartbeat\n\n"
                await asyncio.sleep(1)
        return StreamingResponse(snapshots_for_host(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.post("/api/alerts/preview", dependencies=[Depends(officer)])
    def preview(body: Preview):
        return store.preview(body.warning_id)

    @app.post("/api/alerts/draft", dependencies=[Depends(officer)])
    async def draft(body: Preview):
        return await pilot_advisory.draft(store.preview(body.warning_id))

    @app.post("/api/alerts/translate", dependencies=[Depends(officer)])
    async def translate(body: TranslateBroadcast):
        return await pilot_advisory.translate_broadcast(store.preview(body.warning_id), body.message)

    @app.post("/api/alerts/dispatch", dependencies=[Depends(officer)])
    def dispatch(body: Dispatch):
        translations = body.translations.model_dump() if body.translations else None
        return store.dispatch(body.warning_id, body.title, body.message, translations)

    @app.post("/api/alerts/manual", dependencies=[Depends(officer)])
    def manual_alert(body: ManualTownAlert):
        if not demo and body.kind == "evacuation":
            if not officer_google:
                raise HTTPException(403, "Live evacuation orders require an approved Google officer account")
            if not body.authority_reference:
                raise HTTPException(422, "Enter the official evacuation order reference")
        return store.manual_alert(body)

    @app.post("/api/sim/apply", dependencies=[Depends(officer)])
    def apply_sim(body: Simulation):
        require_drill()
        hazard, risk, data = STATES[body.state]
        return store.record(body.device_id, hazard, body.event_id, data, lambda *_: risk, body.state)

    @app.post("/api/sim/connectivity", dependencies=[Depends(officer)])
    def sim_connectivity(body: Connectivity):
        require_drill()
        return store.heartbeat(body.device_id, body.online)

    @app.get("/api/coverage")
    def coverage():
        return store.coverage()

    @app.post("/api/citizens")
    @app.patch("/api/citizens/me")
    def register(body: Profile, token: str = Depends(citizen)):
        return store.register(token, body.model_dump())

    @app.get("/api/citizens/me/alerts")
    def inbox(after: int = Query(default=0, ge=0), token: str = Depends(citizen)):
        return store.inbox(token, after)

    @app.post("/api/citizens/me/push-token")
    def update_push(body: PushToken, token: str = Depends(citizen)):
        store.update_push_token(token, body.push_token)
        return {"status": "updated"}

    @app.get("/host/google-map", response_class=HTMLResponse)
    def google_map():
        if not maps_key:
            raise HTTPException(404, "Google Maps is not configured")
        page = (HOST_UI / "google-map.html").read_text(encoding="utf-8")
        return HTMLResponse(page.replace("__GOOGLE_MAPS_KEY__", html.escape(maps_key, quote=True)),
                            headers={"Cache-Control": "no-store"})

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/host/")

    if HOST_UI.is_dir():
        mimetypes.add_type("text/javascript", ".mjs")
        app.mount("/host", StaticFiles(directory=HOST_UI, html=True), name="host-ui")
    return app


app = create_app()
