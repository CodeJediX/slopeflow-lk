import os
import base64
import json
from math import atan2, degrees, hypot
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from backend.agents import pilot_advisory
from backend.app.pilot import create_app
from backend.sim.gauge_frame import render_gauge


HOST = {"Authorization": "Bearer officer-test"}
MIR, YAK, PER = "a" * 64, "b" * 64, "c" * 64
FLOOD, LAND = "gph-mir-f01", "kdy-per-l01"


class DualHazardFlow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "demo.sqlite3"
        self.app = create_app(db_path=self.path, demo=True, host_key="officer-test")
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.sequence = 0

    def register(self, token, district, town, push_token=None):
        reply = self.client.post("/api/citizens", headers={"Authorization": f"Bearer {token}"}, json={
            "name": "Test Citizen", "district": district, "town": town, "push_token": push_token,
        })
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()

    def inbox(self, token):
        reply = self.client.get("/api/citizens/me/alerts", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()["alerts"]

    def simulate(self, device, state, event_id=None):
        self.sequence += 1
        reply = self.client.post("/api/sim/apply", headers=HOST, json={
            "device_id": device, "state": state, "event_id": event_id or f"sample-{self.sequence}",
        })
        self.assertEqual(reply.status_code, 200, reply.text)
        return reply.json()

    def warnings(self):
        return self.client.get("/api/warnings", headers=HOST).json()

    def send(self, town):
        alert = next(item for item in self.warnings() if item["town"] == town)
        payload = {"warning_id": alert["warning_id"]}
        preview = self.client.post("/api/alerts/preview", headers=HOST, json=payload)
        self.assertEqual(preview.json()["town"], town)
        self.assertEqual(preview.json()["recipient_count"], 1)
        payload.update(title="Test warning", message="Officer-approved drill.")
        sent = self.client.post("/api/alerts/dispatch", headers=HOST, json=payload)
        duplicate = self.client.post("/api/alerts/dispatch", headers=HOST, json=payload)
        self.assertEqual(sent.status_code, 200, sent.text)
        self.assertEqual(sent.json()["alert_id"], duplicate.json()["alert_id"])
        self.assertTrue(duplicate.json()["duplicate"])

    def test_seven_states_and_town_exclusion(self):
        for token, district, town in [(MIR, "Gampaha", "Miriswatta"), (YAK, "Gampaha", "Yakkala"),
                                      (PER, "Kandy", "Peradeniya")]:
            self.register(token, district, town)
        for device, state in [(FLOOD, "DRY"), (FLOOD, "NORMAL"), (LAND, "NO_SLIDE")]:
            self.assertIsNone(self.simulate(device, state)["alert_id"])
        self.assertEqual(self.warnings(), [])
        for token in [MIR, YAK, PER]:
            self.assertEqual(self.inbox(token), [])

        self.simulate(FLOOD, "SLIGHTLY_ABOVE_THRESHOLD")
        self.simulate(LAND, "MODERATE_SLIDE")
        self.assertEqual(len(self.warnings()), 2)
        for token in [MIR, YAK, PER]:
            self.assertEqual(self.inbox(token), [])
        self.send("Miriswatta")
        self.send("Peradeniya")
        self.assertIsNotNone(self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD")["alert_id"])
        self.assertIsNotNone(self.simulate(LAND, "MAJOR_LANDSLIDE")["alert_id"])
        for token in [MIR, PER]:
            items = self.inbox(token)
            self.assertEqual([(item["severity"], item["dispatch_mode"]) for item in items],
                             [("MODERATE", "MANUAL_HOST"), ("CRITICAL", "AUTO_AGENT")])
            self.assertTrue(all(item["title"].startswith("TEST · ") for item in items))
        self.assertEqual(self.inbox(YAK), [])

    def test_coverage_permissions_and_wrong_hazard(self):
        self.assertEqual(self.client.get("/api/coverage").json(),
                         [{"district": "Gampaha", "towns": ["Miriswatta", "Yakkala"]},
                          {"district": "Kandy", "towns": ["Peradeniya"]},
                          {"district": "Kegalle", "towns": ["Aranayake"]}])
        self.assertEqual(self.client.get("/api/devices").status_code, 401)
        self.assertEqual(self.client.get("/api/citizens/me/alerts").status_code, 401)
        self.assertEqual(self.client.post("/api/devices/heartbeat", headers=HOST, json={"device_id": FLOOD}).status_code, 403)
        response = self.client.post("/api/sim/apply", headers=HOST,
                                    json={"device_id": LAND, "state": "DRY", "event_id": "wrong-type"})
        self.assertEqual(response.status_code, 409)
        response = self.client.post("/api/citizens", headers={"Authorization": f"Bearer {MIR}"},
                                    json={"name": "Test", "district": "Kandy", "town": "Yakkala"})
        self.assertEqual(response.status_code, 409)

    def test_aranayake_telemetry_and_town_alerts(self):
        device = "kgl-ara-l01"
        route = f"/api/devices/{device}/telemetry"
        baseline = self.client.get(route, headers=HOST).json()
        self.assertEqual(baseline["node"]["town"], "Aranayake")
        self.assertEqual(len(baseline["telemetry"]), 1)
        self.assertEqual(baseline["telemetry"][0]["event_id"], "pilot-slope-baseline")
        self.assertEqual(self.warnings(), [])
        aranayake = "d" * 64
        self.register(aranayake, "Kegalle", "Aranayake")
        self.register(PER, "Kandy", "Peradeniya")
        self.simulate(device, "MODERATE_SLIDE")
        self.send("Aranayake")
        self.simulate(device, "MAJOR_LANDSLIDE")
        with TestClient(create_app(db_path=self.path, demo=True, host_key="officer-test")) as reopened:
            rows = reopened.get(route, headers=HOST).json()["telemetry"]
        self.assertEqual([row["risk_state"] for row in rows], ["CRITICAL", "MODERATE", "NORMAL"])
        self.assertEqual([row["soil_moisture_pct"] for row in rows], [92, 63, 25])
        for row in rows:
            self.assertEqual(row["simulated"], 1)
            self.assertIsNone(row["water_level_cm"])
            tilt = degrees(atan2(hypot(row["axis_x"], row["axis_y"]), row["axis_z"]))
            self.assertAlmostEqual(tilt, row["tilt_delta_deg"], places=2)
        self.assertEqual(len(self.inbox(aranayake)), 2)
        self.assertEqual(self.inbox(PER), [])

    def test_officer_report_filters_period_and_excludes_citizen_details(self):
        route = "/api/host/report"
        self.assertEqual(self.client.get(route).status_code, 401)
        self.assertEqual(self.client.get(route + "?days=0", headers=HOST).status_code, 422)
        self.register(MIR, "Gampaha", "Miriswatta")
        self.simulate(FLOOD, "NORMAL", "older-flood")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE telemetry_logs SET recorded_at=recorded_at-172800 WHERE event_id='older-flood'")
        self.simulate(FLOOD, "SLIGHTLY_ABOVE_THRESHOLD")
        self.send("Miriswatta")
        self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD")
        flood_response = self.client.get(route + "?scope=flood&days=1", headers=HOST)
        flood = flood_response.json()
        self.assertEqual(flood["samples"], 2)
        self.assertEqual(flood["missing"], 3)
        self.assertEqual((flood["manual_alerts"], flood["automatic_alerts"]), (1, 1))
        self.assertEqual({node["hazard_type"] for node in flood["sensors"]}, {"FLOOD"})
        self.assertEqual(flood["sensors"][0]["peak_water_cm"], 95)
        self.assertNotIn("Test Citizen", flood_response.text)
        older = self.client.get(route + "?scope=flood&days=7", headers=HOST).json()
        self.assertEqual(older["samples"], 3)
        landslide = self.client.get(route + "?scope=landslide&days=1", headers=HOST).json()
        self.assertEqual(landslide["samples"], 2)
        self.assertEqual({node["peak_tilt_deg"] for node in landslide["sensors"]}, {0.4})
        quality = self.client.get(route + "?scope=quality&days=1", headers=HOST).json()
        self.assertEqual(len(quality["sensors"]), 6)

    def test_status_checks_database_and_only_shares_configuration_flags(self):
        route = "/api/host/technology"
        self.assertEqual(self.client.get(route).status_code, 401)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "placeholder-for-test", "FLOODSENTINEL_LIVE_MODEL": "test-live",
                                     "FLOODSENTINEL_DRAFT_ENGINE": "adk", "GOOGLE_API_KEY": ""}):
            reply = self.client.get(route, headers=HOST)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json()["sensor_count"], 6)
        self.assertTrue(reply.json()["google"]["gemini"])
        self.assertTrue(reply.json()["google"]["gemini_live"])
        self.assertFalse(reply.json()["google"]["adk"])
        self.assertNotIn("placeholder-for-test", reply.text)
        with patch.object(self.app.state.store, "connect", side_effect=sqlite3.OperationalError("database unavailable")):
            reply = self.client.get(route, headers=HOST)
        self.assertEqual(reply.status_code, 200)
        self.assertIsNone(reply.json()["sensor_count"])
        self.assertNotIn("database unavailable", reply.text)

    def test_location_change_cancels_current_audience(self):
        self.register(MIR, "Gampaha", "Miriswatta", "test-token-1")
        self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD")
        self.assertEqual(len(self.app.state.store.push_batch()), 1)
        self.assertEqual(len(self.inbox(MIR)), 1)
        changed = self.register(MIR, "Gampaha", "Yakkala", "test-token-1")
        self.assertEqual(changed["location_revision"], 2)
        self.assertEqual(self.app.state.store.push_batch(), [])
        self.assertEqual(self.inbox(MIR), [])
        self.simulate("gph-yak-f01", "WAY_ABOVE_THRESHOLD")
        self.assertEqual([item["town"] for item in self.inbox(MIR)], ["Yakkala"])

    def test_retries_persistence_recovery_and_offline(self):
        self.register(MIR, "Gampaha", "Miriswatta")
        self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD", "identical")
        self.assertTrue(self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD", "identical")["duplicate"])
        self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD")
        self.assertEqual(len(self.inbox(MIR)), 1)
        response = self.client.post("/api/sim/connectivity", headers=HOST, json={"device_id": FLOOD, "online": False})
        self.assertEqual(response.json()["sim_status"], "OFFLINE")
        self.simulate(FLOOD, "NORMAL")
        self.simulate(FLOOD, "WAY_ABOVE_THRESHOLD")
        with TestClient(create_app(db_path=self.path, demo=True)) as reopened:
            response = reopened.get("/api/citizens/me/alerts", headers={"Authorization": f"Bearer {MIR}"})
        self.assertEqual(len(response.json()["alerts"]), 2)
        telemetry = self.client.get(f"/api/devices/{FLOOD}/telemetry", headers=HOST).json()
        self.assertEqual(telemetry["node"]["sim_status"], "ONLINE")
        self.assertEqual(len(telemetry["telemetry"]), 4)

    def test_schema_migration_preserves_legacy_records(self):
        target = Path(self.temp.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(target)) as db, db:
            db.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY, english_text TEXT)")
            db.execute("INSERT INTO alerts(english_text) VALUES('historical')")
        create_app(db_path=target, demo=True)
        with closing(sqlite3.connect(target)) as db:
            self.assertEqual(db.execute("SELECT english_text FROM legacy_trilingual_alerts").fetchone()[0], "historical")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM alerts").fetchone()[0], 0)

    def test_draft_without_model_and_snapshot(self):
        self.simulate(FLOOD, "SLIGHTLY_ABOVE_THRESHOLD")
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "FLOODSENTINEL_OLLAMA_URL": ""}):
            response = self.client.post("/api/alerts/draft", headers=HOST,
                                        json={"warning_id": self.warnings()[0]["warning_id"]})
        self.assertEqual(response.json()["source"], "Standard template")
        snapshot = self.client.get(f"/api/devices/{FLOOD}/snapshot", headers=HOST)
        self.assertEqual(snapshot.status_code, 200)
        self.assertTrue(snapshot.content.startswith(b"\xff\xd8"))

    def test_gemma_draft_omits_mislabeled_translations(self):
        self.simulate(FLOOD, "SLIGHTLY_ABOVE_THRESHOLD")
        gemma_result = {"source": "Google ADK · Gemma · gemma-3-270m-it", "english": "This is a drill.",
                        "sinhala": "This is a drill.", "tamil": "இது ஓர் ஒத்திகை."}
        with patch.dict(os.environ, {"FLOODSENTINEL_DRAFT_ENGINE": "adk"}), \
                patch.object(pilot_advisory, "adk_draft", return_value=gemma_result):
            warnings = self.warnings()
            response = self.client.post("/api/alerts/draft", headers=HOST,
                                        json={"warning_id": warnings[0]["warning_id"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "Google ADK · Gemma · gemma-3-270m-it")
        self.assertEqual(response.json()["sinhala"], "")
        self.assertEqual(response.json()["tamil"], "இது ஓர் ஒத்திகை.")

    def test_three_language_broadcast_uses_one_town_alert(self):
        sinhala = "මෙය අභ්‍යාසයකි. කිසිදු ක්‍රියාමාර්ගයක් අවශ්‍ය නොවේ."
        tamil = "இது ஓர் ஒத்திகை. எந்த நடவடிக்கையும் தேவையில்லை."
        self.register(MIR, "Gampaha", "Miriswatta")
        self.register(YAK, "Gampaha", "Yakkala")
        self.simulate(FLOOD, "SLIGHTLY_ABOVE_THRESHOLD")
        warning_id = self.warnings()[0]["warning_id"]
        english = "This is a flood drill for Miriswatta. No action is required."

        async def translate(client, url, *, params):
            self.assertEqual(url, "https://api.mymemory.translated.net/get")
            self.assertEqual(params["q"], english)
            self.assertEqual(params["mt"], "1")
            text = {"en|si": sinhala, "en|ta": tamil}[params["langpair"]]
            return httpx.Response(200, request=httpx.Request("GET", url), json={
                "responseStatus": 200, "responseData": {"translatedText": text},
            })

        with patch.object(httpx.AsyncClient, "get", translate):
            result = self.client.post("/api/alerts/translate", headers=HOST,
                                      json={"warning_id": warning_id, "message": english})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"sinhala": sinhala, "tamil": tamil,
                                        "sources": {"sinhala": "MyMemory translation", "tamil": "MyMemory translation"}})

        body = {"warning_id": warning_id, "title": "Flood drill", "message": english}
        bad = self.client.post("/api/alerts/dispatch", headers=HOST,
                               json=body | {"translations": {"sinhala": sinhala, "tamil": english}})
        self.assertEqual(bad.status_code, 422)
        body["translations"] = {"sinhala": sinhala, "tamil": tamil}
        result = self.client.post("/api/alerts/dispatch", headers=HOST, json=body).json()
        duplicate = self.client.post("/api/alerts/dispatch", headers=HOST, json=body).json()
        self.assertEqual(result, {"alert_id": duplicate["alert_id"], "recipient_count": 1, "duplicate": False})
        self.assertTrue(duplicate["duplicate"])
        inbox = self.inbox(MIR)
        self.assertEqual(len(inbox), 1)
        self.assertEqual(inbox[0]["message"], f"English\nDrill only. {english}\n\n"
                                              f"සිංහල\nමෙය අභ්‍යාසයක් පමණි. {sinhala}\n\n"
                                              f"தமிழ்\nஇது ஓர் ஒத்திகை மட்டுமே. {tamil}")
        self.assertEqual(self.inbox(YAK), [])

    def test_manual_evacuation_drill_is_critical_and_town_scoped(self):
        self.register(PER, "Kandy", "Peradeniya")
        self.register(YAK, "Gampaha", "Yakkala")
        route = "/api/alerts/manual"
        body = {"device_id": LAND, "kind": "evacuation", "event_id": "exercise-1",
                "title": "Exercise", "message": "Evacuation exercise only.", "translations": {
                    "sinhala": "මෙය අභ්‍යාසයකි.", "tamil": "இது ஓர் ஒத்திகை.",
                }}
        self.assertEqual(self.client.post(route, json=body).status_code, 401)
        result = self.client.post(route, headers=HOST, json=body).raise_for_status().json()
        duplicate = self.client.post(route, headers=HOST, json=body).raise_for_status().json()
        self.assertEqual(result["alert_id"], duplicate["alert_id"])
        self.assertTrue(duplicate["duplicate"])
        alerts = self.inbox(PER)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["severity"], "CRITICAL")
        self.assertTrue(alerts[0]["title"].startswith("TEST · EVACUATION"))
        self.assertEqual(self.inbox(YAK), [])

    def test_live_devices_require_distinct_credentials_and_calibration(self):
        base = {"district": "Gampaha", "town": "Twinned", "latitude": 7.0, "longitude": 80.0}
        flood = base | {"device_id": "f01", "name": "Flood", "hazard_type": "FLOOD", "rules": {
            "overflow_cm": 100, "moderate_pct": 60, "critical_pct": 90, "hysteresis_pct": 2,
            "critical_tto_min": 5, "moderate_tto_min": 20, "reported_ratio_tolerance_pct": 3,
        }}
        hillside = base | {"device_id": "l01", "name": "Landslide", "hazard_type": "LANDSLIDE", "district": "Kandy",
                           "rules": {"moderate_tilt_deg": 5, "critical_tilt_deg": 12,
                                     "moderate_moisture_pct": 60, "critical_moisture_pct": 80}}
        with TestClient(create_app(db_path=Path(self.temp.name) / "live.sqlite3", demo=False, host_key="h" * 25,
                                   device_keys={"f01": "f" * 25, "l01": "l" * 25},
                                   provisioned_nodes=[flood, hillside])) as client:
            for token, district in [(MIR, "Gampaha"), (PER, "Kandy")]:
                response = client.post("/api/citizens", headers={"Authorization": f"Bearer {token}"},
                                       json={"name": "Test Resident", "district": district, "town": "Twinned"})
                self.assertEqual(response.status_code, 200)
            headers = {"Authorization": "Bearer " + "f" * 25}
            body = {"device_id": "f01", "event_id": "test-live", "water_level_cm": 95, "threshold_pct": 35}
            self.assertEqual(client.post("/api/telemetry/flood", headers=headers, json=body).status_code, 409)
            response = client.post("/api/telemetry/flood", headers=headers, json=body | {"threshold_pct": 95})
            self.assertEqual(response.json()["risk_state"], "CRITICAL")
            for token, count in [(MIR, 1), (PER, 0)]:
                inbox = client.get("/api/citizens/me/alerts", headers={"Authorization": f"Bearer {token}"})
                self.assertEqual(len(inbox.json()["alerts"]), count)
            body = {"device_id": "l01", "event_id": "tilt-1", "axis_x": .2, "axis_y": .1, "axis_z": .9,
                    "tilt_delta_deg": 15, "soil_moisture_pct": 85}
            self.assertEqual(client.post("/api/telemetry/landslide", headers=headers, json=body).status_code, 403)
            response = client.post("/api/telemetry/landslide", headers={"Authorization": "Bearer " + "l" * 25}, json=body)
            self.assertEqual(response.json()["risk_state"], "CRITICAL")


class ModelContract(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_receives_a_jpeg_and_returns_structured_gauge_observation(self):
        frame = render_gauge(53)

        def fake_gemini(request):
            self.assertEqual(request.url.host, "generativelanguage.googleapis.com")
            data = json.loads(request.content)
            image = data["contents"][0]["parts"][1]["inlineData"]
            self.assertEqual(image["mimeType"], "image/jpeg")
            self.assertEqual(base64.b64decode(image["data"]), frame)
            answer = json.dumps({"visible_waterline_cm": 53, "confidence": "high", "observation": "A graduated staff is visible."})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": answer}]}}]})

        client = httpx.AsyncClient(transport=httpx.MockTransport(fake_gemini))
        with patch.dict(os.environ, {"GEMINI_API_KEY": "local-test-fixture", "FLOODSENTINEL_VERTEX_PROJECT": ""}):
            with patch.object(pilot_advisory.httpx, "AsyncClient", return_value=client):
                observation = await pilot_advisory.inspect_gauge(frame)
        self.assertEqual(observation["visible_waterline_cm"], 53)
        self.assertTrue(observation["source"].startswith("Gemini"))


class HostedConfiguration(unittest.TestCase):
    def test_hosted_config_requires_an_officer_key_and_absolute_database_path(self):
        with patch.dict(os.environ, {"FLOODSENTINEL_HOSTED": "1", "FLOODSENTINEL_DB_PATH": ""}):
            with self.assertRaisesRegex(ValueError, "dedicated officer key"):
                create_app(demo=True, host_key="floodsentinel-demo")
            with self.assertRaisesRegex(ValueError, "absolute persistent database path"):
                create_app(demo=True, host_key="test-hosted-credentials-need-length")

    def test_hosted_journal_preserves_state_across_application_reloads(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "FLOODSENTINEL_HOSTED": "1", "FLOODSENTINEL_SQLITE_JOURNAL": "DELETE",
        }):
            db = Path(tmp).absolute() / "persistent.sqlite3"
            options = {"db_path": db, "demo": True, "host_key": "test-hosted-credentials-need-length"}
            host_headers = {"Authorization": "Bearer " + options["host_key"]}
            citizen_headers = {"Authorization": "Bearer " + MIR}
            with TestClient(create_app(**options)) as client:
                self.assertTrue(client.get("/api/health").json()["hosted"])
                self.assertEqual(client.get("/api/host/config", headers={
                    "Authorization": "Bearer floodsentinel-demo",
                }).status_code, 403)
                response = client.post("/api/citizens", headers=citizen_headers, json={
                    "name": "Hosting test", "district": "Gampaha", "town": "Miriswatta",
                })
                self.assertEqual(response.status_code, 200)
                response = client.post("/api/sim/apply", headers=host_headers, json={
                    "device_id": FLOOD, "state": "WAY_ABOVE_THRESHOLD", "event_id": "hosting-test",
                })
                self.assertEqual(response.status_code, 200)
            with TestClient(create_app(**options)) as restarted:
                inbox = restarted.get("/api/citizens/me/alerts", headers=citizen_headers)
                self.assertEqual(inbox.headers["cache-control"], "no-store")
                self.assertEqual([alert["town"] for alert in inbox.json()["alerts"]], ["Miriswatta"])
