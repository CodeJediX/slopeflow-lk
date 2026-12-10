from dataclasses import dataclass, field
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import time
from urllib.parse import urlencode, urlsplit

from fastapi import HTTPException
from fastapi.responses import RedirectResponse, Response
from google.auth.exceptions import GoogleAuthError
import httpx


SESSION = "__Host-slopeflow_officer"
STATE = "__Host-slopeflow_login"
FLOW_SECONDS = 600
SESSION_SECONDS = 28800
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def verify_google_token(token, client_id):
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token

    class BoundedRequest(Request):
        def __call__(self, *args, **kwargs):
            kwargs["timeout"] = 8
            return super().__call__(*args, **kwargs)

    return verify_oauth2_token(token, BoundedRequest(), client_id)


@dataclass(frozen=True)
class GoogleOfficer:
    client_id: str
    client_secret: str = field(repr=False)
    origin: str
    officers: frozenset[str]
    allow_visitors: bool = False

    @classmethod
    def from_env(cls, *, allow_visitors=False):
        filename = os.getenv("SLOPEFLOW_GOOGLE_OAUTH_FILE")
        if not filename:
            return None
        settings = json.loads(Path(filename).read_text(encoding="utf-8-sig"))
        origin = settings["origin"].rstrip("/")
        url = urlsplit(origin)
        officers = frozenset(email.strip().casefold() for email in settings["officers"] if email.strip())
        if (url.scheme != "https" or not url.hostname or url.username or url.password or url.path or
                url.query or url.fragment or not officers or not all("@" in email for email in officers) or
                not settings["client_id"].endswith(".apps.googleusercontent.com") or not settings["client_secret"]):
            raise ValueError("Invalid Google sign-in settings. Supply an HTTPS origin and approved officer emails.")
        return cls(settings["client_id"], settings["client_secret"], origin, officers, allow_visitors)

    @property
    def redirect_uri(self):
        return self.origin + "/api/auth/google/callback"

    def start(self, store, reports):
        state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
        now = time.time()
        with store.connect(write=True) as db:
            db.execute("DELETE FROM officer_google_flows WHERE expires_at<=?", (now,))
            db.execute("INSERT INTO officer_google_flows VALUES (?, ?, ?, ?, ?)",
                       (digest(state), nonce, verifier, int(reports), now + FLOW_SECONDS))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        query = urlencode({"client_id": self.client_id, "redirect_uri": self.redirect_uri,
                           "response_type": "code", "scope": "openid email", "state": state,
                           "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
                           "prompt": "select_account"})
        response = RedirectResponse(AUTH_ENDPOINT + "?" + query, status_code=303,
                                    headers={"Referrer-Policy": "no-referrer"})
        response.set_cookie(STATE, state, max_age=FLOW_SECONDS, secure=True, httponly=True, samesite="lax")
        return response

    def finish(self, store, request, state, code):
        cookie = request.cookies.get(STATE, "")
        if not state or not secrets.compare_digest(digest(state), digest(cookie)):
            return self.redirect("expired")
        now = time.time()
        with store.connect(write=True) as db:
            flow = db.execute(
                "DELETE FROM officer_google_flows WHERE state_hash=? AND expires_at>? RETURNING *",
                (digest(state), now),
            ).fetchone()
        if not flow:
            return self.redirect("expired")
        if not code:
            return self.redirect("cancelled", bool(flow["reports"]))
        try:
            token = httpx.post(TOKEN_ENDPOINT, timeout=10, data={
                "code": code, "client_id": self.client_id, "client_secret": self.client_secret,
                "redirect_uri": self.redirect_uri, "grant_type": "authorization_code",
                "code_verifier": flow["verifier"],
            })
            token.raise_for_status()
            claims = verify_google_token(token.json()["id_token"], self.client_id)
        except (httpx.HTTPError, GoogleAuthError, KeyError, ValueError, TypeError):
            return self.redirect("provider", bool(flow["reports"]))
        if not isinstance(claims.get("sub"), str) or not claims["sub"] or claims.get("nonce") != flow["nonce"]:
            return self.redirect("expired", bool(flow["reports"]))
        email = str(claims.get("email", "")).casefold()
        google_managed = email.endswith("@gmail.com") or bool(claims.get("hd"))
        if (claims.get("email_verified") is not True or "@" not in email or not google_managed or
                (not self.allow_visitors and email not in self.officers)):
            return self.redirect("denied", bool(flow["reports"]))
        session = secrets.token_urlsafe(48)
        now = time.time()
        with store.connect(write=True) as db:
            db.execute("INSERT OR IGNORE INTO officer_google_identities VALUES (?, ?)", (email, claims["sub"]))
            identity = db.execute("SELECT subject FROM officer_google_identities WHERE email=?", (email,)).fetchone()
            if identity["subject"] != claims["sub"]:
                return self.redirect("denied", bool(flow["reports"]))
            db.execute("DELETE FROM officer_google_sessions WHERE expires_at<=? OR session_hash=?",
                       (now, digest(request.cookies.get(SESSION, ""))))
            db.execute("INSERT INTO officer_google_sessions VALUES (?, ?, ?, ?)",
                       (digest(session), email, claims["sub"], now + SESSION_SECONDS))
        response = self.redirect(reports=bool(flow["reports"]))
        response.set_cookie(SESSION, session, max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="lax")
        return response

    def require(self, store, request):
        token = request.cookies.get(SESSION)
        if not token:
            raise HTTPException(401, "Sign in with your Google account" if self.allow_visitors
                                else "Sign in with an approved Google account")
        if request.method not in {"GET", "HEAD"} and request.headers.get("Origin") != self.origin:
            raise HTTPException(403, "This action must come from the officer console")
        with store.connect() as db:
            session = db.execute("""SELECT email FROM officer_google_sessions
                                 JOIN officer_google_identities USING (email, subject)
                                 WHERE session_hash=? AND expires_at>?""", (digest(token), time.time())).fetchone()
        if not session or (not self.allow_visitors and session["email"] not in self.officers):
            raise HTTPException(401, "Your sign-in session has expired")
        return "officer"

    def signout(self, store, request):
        self.require(store, request)
        with store.connect(write=True) as db:
            db.execute("DELETE FROM officer_google_sessions WHERE session_hash=?", (digest(request.cookies[SESSION]),))
        response = Response(status_code=204)
        response.delete_cookie(SESSION, secure=True, httponly=True, samesite="lax")
        return response

    @staticmethod
    def redirect(error="", reports=False):
        path = "/host/" + ("?sign_in=" + error if error else "") + ("#reports" if reports else "")
        response = RedirectResponse(path, status_code=303, headers={"Referrer-Policy": "no-referrer"})
        response.delete_cookie(STATE, secure=True, httponly=True, samesite="lax")
        return response

