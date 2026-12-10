import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
import httpx

from backend.app import officer_google
from backend.app.pilot import create_app


ORIGIN = "https://officer.example.test"
APPROVED = "approved-officer@gmail.com"
LEGACY = {"Authorization": "Bearer " + "legacy-officer-key-for-test"}


class GoogleOfficerFlow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture = Path(tmp.name)
        config = fixture / "google-oauth.json"
        config.write_text(json.dumps({
            "origin": ORIGIN, "client_id": "slopeflow-test.apps.googleusercontent.com",
            "client_secret": "test-only-client-secret", "officers": [APPROVED],
        }), encoding="utf-8")
        self.path = fixture / "officers.sqlite3"
        self.config = config
        with patch.dict("os.environ", {"SLOPEFLOW_GOOGLE_OAUTH_FILE": str(config)}):
            self.app = create_app(db_path=self.path, demo=True, host_key=LEGACY["Authorization"][7:])
        self.client = TestClient(self.app, base_url=ORIGIN, follow_redirects=False)
        self.addCleanup(self.client.close)

    def begin(self):
        start = self.client.get("/api/auth/google/start?page=reports")
        self.assertEqual(start.status_code, 303)
        self.assertIn("HttpOnly", start.headers["set-cookie"])
        self.assertIn("Secure", start.headers["set-cookie"])
        parts = urlsplit(start.headers["location"])
        self.assertEqual(parts.hostname, "accounts.google.com")
        return {key: values[0] for key, values in parse_qs(parts.query).items()}

    def finish(self, params, **claims):
        result = {"email": APPROVED, "email_verified": True, "sub": "officer-identity", "nonce": params["nonce"]}
        result.update(claims)
        response = httpx.Response(200, json={"id_token": "mocked-google-token"},
                                  request=httpx.Request("POST", officer_google.TOKEN_ENDPOINT))
        with patch.object(officer_google.httpx, "post", return_value=response) as exchange, \
                patch.object(officer_google, "verify_google_token", return_value=result) as verify:
            callback = self.client.get("/api/auth/google/callback", params={"code": "test-code", "state": params["state"]})
        self.assertEqual(exchange.call_args.kwargs["data"]["redirect_uri"], ORIGIN + "/api/auth/google/callback")
        self.assertTrue(exchange.call_args.kwargs["data"]["code_verifier"])
        verify.assert_called_once_with("mocked-google-token", "slopeflow-test.apps.googleusercontent.com")
        return callback

    def test_signin_full_access_signout_and_old_key_disabled(self):
        self.assertEqual(self.client.get("/api/health").json()["officer_auth"], "google")
        self.assertEqual(self.client.get("/api/devices", headers=LEGACY).status_code, 401)
        begin = self.begin()
        self.assertEqual(begin["scope"], "openid email")
        self.assertEqual(begin["code_challenge_method"], "S256")
        callback = self.finish(begin)
        self.assertEqual(callback.headers["location"], "/host/#reports")
        self.assertIn(officer_google.SESSION, self.client.cookies)
        for route in ("/api/host/config", "/api/devices", "/api/warnings", "/api/host/report", "/api/host/technology"):
            self.assertEqual(self.client.get(route).status_code, 200, route)
        sample = {"device_id": "gph-mir-f01", "state": "NORMAL", "event_id": "demo-google-signin"}
        self.assertEqual(self.client.post("/api/sim/apply", headers={"Origin": "https://other.test"}, json=sample).status_code, 403)
        self.assertEqual(self.client.post("/api/sim/apply", headers={"Origin": ORIGIN}, json=sample).status_code, 200)
        self.assertEqual(self.client.post("/api/auth/signout", headers={"Origin": ORIGIN}).status_code, 204)
        self.assertEqual(self.client.get("/api/devices").status_code, 401)
        self.assertEqual(self.client.get("/api/coverage").status_code, 200)

    def test_unapproved_unverified_and_changed_identity_refused(self):
        for claims in ({"email": "stranger@gmail.com"}, {"email_verified": False}, {"nonce": "incorrect"}):
            callback = self.finish(self.begin(), **claims)
            self.assertIn("sign_in=", callback.headers["location"])
            self.assertEqual(self.client.get("/api/devices").status_code, 401)
        self.finish(self.begin())
        self.client.post("/api/auth/signout", headers={"Origin": ORIGIN})
        callback = self.finish(self.begin(), sub="new-account-using-old-email")
        self.assertIn("sign_in=denied", callback.headers["location"])
        self.assertEqual(self.client.get("/api/devices").status_code, 401)

    def test_wrong_browser_and_reused_callback_are_rejected_before_exchange(self):
        params = self.begin()
        callback = {"code": "test-code", "state": params["state"]}
        with TestClient(self.app, base_url=ORIGIN, follow_redirects=False) as other, \
                patch.object(officer_google.httpx, "post") as exchange:
            result = other.get("/api/auth/google/callback", params=callback)
            self.assertIn("sign_in=expired", result.headers["location"])
            exchange.assert_not_called()
        self.finish(params)
        with patch.object(officer_google.httpx, "post") as exchange:
            replay = self.client.get("/api/auth/google/callback", params=callback)
            self.assertIn("sign_in=expired", replay.headers["location"])
            exchange.assert_not_called()

    def test_demo_google_users_can_run_the_shared_pilot(self):
        with patch.dict("os.environ", {"SLOPEFLOW_GOOGLE_OAUTH_FILE": str(self.config), "SLOPEFLOW_GOOGLE_DEMO_VISITORS": "1"}):
            app = create_app(db_path=self.path, demo=True)
        self.client.close()
        with TestClient(app, base_url=ORIGIN, follow_redirects=False) as self.client:
            self.assertTrue(self.client.get("/api/health").json()["google_demo_access"])
            denied = self.finish(self.begin(), email="visitor@gmail.com", email_verified=False)
            self.assertIn("sign_in=denied", denied.headers["location"])
            result = self.finish(self.begin(), email="visitor@gmail.com", sub="visitor-subject")
            self.assertEqual(result.headers["location"], "/host/#reports")
            self.assertEqual(self.client.get("/api/host/config").json()["role"], "officer")
            for route in ("/api/devices", "/api/host/report", "/api/host/technology", "/api/warnings"):
                self.assertEqual(self.client.get(route).status_code, 200, route)
            headers = {"Origin": ORIGIN}
            sample = {"device_id": "gph-mir-f01", "state": "SLIGHTLY_ABOVE_THRESHOLD", "event_id": "judge-drill"}
            self.assertEqual(self.client.post("/api/sim/apply", headers=headers, json=sample).status_code, 200)
            warning = self.client.get("/api/warnings").json()[0]["warning_id"]
            sent = self.client.post("/api/alerts/dispatch", headers=headers, json={"warning_id": warning,
                                    "title": "Judge test", "message": "Demo broadcast"})
            self.assertEqual(sent.status_code, 200)
            self.assertIn("alert_id", sent.json())
            self.assertEqual(self.client.post("/api/auth/signout", headers=headers).status_code, 204)
            self.finish(self.begin(), email="user@example.org", hd="example.org", sub="workspace-user")
            self.assertEqual(self.client.get("/api/host/config").json()["role"], "officer")
            self.client.post("/api/auth/signout", headers=headers)
            self.finish(self.begin())
            self.assertEqual(self.client.get("/api/host/config").json()["role"], "officer")
