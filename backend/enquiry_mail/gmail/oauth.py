"""Signing in to Google for one person's Gmail, for an app on their own computer (authorization code with PKCE)."""
from __future__ import annotations

import base64
import hashlib
import json
import secrets as random_
import threading
import time
from urllib.parse import urlencode

import httpx

from .. import secrets
from ..errors import AppError

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
SCOPES = ("https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.compose")
START_LIFETIME = 600


def read_client_file(text: str) -> tuple[str, str]:
    """Client ID and secret from the JSON file Google gives for a "Desktop app" client."""
    try:
        data = json.loads(text)
    except ValueError:
        raise AppError("client_file", "This is not the Google client file. Download it again from Google Cloud. Its name ends in .json.") from None
    if isinstance(data, dict) and "web" in data:
        raise AppError("client_file", "This Google client file is for a web app. In Google Cloud, create a client of type Desktop app and use its file.")
    d = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(d, dict) or not str(d.get("client_id", "")).endswith(".apps.googleusercontent.com") or not isinstance(d.get("client_secret", ""), str):
        raise AppError("client_file", "This is not the Google client file. Download it again from Google Cloud. Its name ends in .json.")
    return d["client_id"], d.get("client_secret", "")


class OAuth:
    def __init__(self, client_id: str, redirect: str, *, client: httpx.Client | None = None, clock=time.time):
        self.client_id, self._redirect, self._clock = client_id, redirect, clock
        self._http = client or httpx.Client(timeout=20)
        self._pending: dict[str, tuple[str, float]] = {}
        self._access, self._expires = "", 0.0
        self._lock = threading.RLock()

    @property
    def connected(self) -> bool:
        return bool(self.client_id and secrets.get("google_refresh_token"))

    def start(self) -> str:
        """The address of Google's sign-in page. Each one works once, for ten minutes."""
        if not self.client_id:
            raise AppError("no_client", "Choose your Google client file in Settings first.")
        now = self._clock()
        with self._lock:
            self._pending = {s: p for s, p in self._pending.items() if p[1] > now}
            state, verifier = random_.token_urlsafe(32), random_.token_urlsafe(64)
            self._pending[state] = (verifier, now + START_LIFETIME)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        return f"{AUTH}?" + urlencode({"client_id": self.client_id, "redirect_uri": self._redirect, "response_type": "code", "scope": " ".join(SCOPES), "state": state,
                                       "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account"})

    def finish(self, state: str, code: str) -> None:
        with self._lock:
            verifier, expires = self._pending.pop(state, ("", 0.0))
        if not verifier or expires < self._clock():
            raise AppError("bad_state", "This sign-in has expired or was not started here. Start again from Settings.", 400)
        d = self._post({"grant_type": "authorization_code", "code": code, "code_verifier": verifier, "redirect_uri": self._redirect})
        granted = set(str(d.get("scope", "")).split())
        if not set(SCOPES) <= granted:
            self._revoke(d.get("refresh_token") or d.get("access_token") or "")
            raise AppError("scopes", "Both Gmail permissions are needed. Start again and tick both boxes.", 403)
        if not d.get("refresh_token"):
            raise AppError("no_refresh", "Google did not give lasting access. Remove Enquiry Mail at myaccount.google.com/permissions and start again.", 502)
        with self._lock:
            secrets.put("google_refresh_token", d["refresh_token"])
            self._keep(d)

    def token(self, refresh: bool = False) -> str:
        with self._lock:
            if self._access and not refresh and self._clock() < self._expires - 60:
                return self._access
            saved = secrets.get("google_refresh_token")
            if not saved or not self.client_id:
                raise AppError("not_connected", "Gmail is not connected. Connect it in Settings.", 401)
            self._keep(self._post({"grant_type": "refresh_token", "refresh_token": saved}))
            return self._access

    def disconnect(self) -> bool:
        """Forgets the access here, and asks Google to end it. Returns whether Google confirmed."""
        with self._lock:
            saved = secrets.get("google_refresh_token")
            secrets.delete("google_refresh_token")
            self._access, self._expires, self._pending = "", 0.0, {}
        return not saved or self._revoke(saved)

    def _revoke(self, token: str) -> bool:
        try:
            return bool(token) and self._http.post(REVOKE, data={"token": token}).status_code == 200
        except httpx.HTTPError:
            return False

    def _keep(self, d: dict) -> None:
        self._access, self._expires = d["access_token"], self._clock() + float(d.get("expires_in") or 300)

    def _post(self, data: dict) -> dict:
        secret = secrets.get("google_client_secret")
        try:
            r = self._http.post(TOKEN, data={**data, "client_id": self.client_id, **({"client_secret": secret} if secret else {})})
            d = r.json()
        except httpx.HTTPError:
            raise AppError("network", "Google could not be reached. Check the internet connection.", 502) from None
        except ValueError:
            d = {}
        if r.status_code == 200 and isinstance(d, dict) and d.get("access_token"):
            return d
        error = d.get("error", "") if isinstance(d, dict) else ""
        if error == "invalid_grant" and data["grant_type"] == "refresh_token":
            secrets.delete("google_refresh_token")
            self._access = ""
            raise AppError("reconnect", "Gmail access has ended. Connect Gmail again in Settings.", 401)
        if error in ("invalid_client", "unauthorized_client"):
            raise AppError("client_file", "Google did not accept the client file. Choose it again in Settings.", 401)
        raise AppError("oauth", "Google did not complete the sign-in. Start again from Settings.", 502)
