"""The only place that talks to the Gmail API.

Google has no permission for "drafts only": gmail.compose also allows sending. So this client holds a fixed list of
permitted calls. Sending, deleting and searching the inbox are not on it, and anything not on it is refused here.
"""
from __future__ import annotations

import random
import re
import time
from typing import Callable

import httpx

from ..errors import AppError

BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
_ID = r"(?!send$)[\w-]{1,128}"
PERMITTED = (
    ("GET", r"/profile"), ("GET", rf"/threads/{_ID}"), ("GET", rf"/messages/{_ID}"), ("GET", rf"/messages/{_ID}/attachments/[\w-]{{1,2048}}"),
    ("GET", r"/drafts"), ("GET", rf"/drafts/{_ID}"), ("POST", r"/drafts"), ("PUT", rf"/drafts/{_ID}"),
)


class Gmail:
    def __init__(self, token: Callable[[bool], str], *, client: httpx.Client | None = None, sleep=time.sleep):
        """token(refresh) returns an access token, and a new one when refresh is true."""
        self._token, self._sleep = token, sleep
        self._http = client or httpx.Client(timeout=httpx.Timeout(40, connect=10))

    def _call(self, method: str, path: str, *, params: dict | None = None, body: dict | None = None) -> dict:
        if not any(method == m and re.fullmatch(p, path, re.A) for m, p in PERMITTED):
            raise AppError("not_permitted", "Enquiry Mail does not do this in Gmail.", 403)
        reading, refreshed = method == "GET", False
        for attempt in range(4):
            last = attempt == 3
            try:
                r = self._http.request(method, BASE + path, params=params, json=body, headers={"Authorization": f"Bearer {self._token(refreshed)}"})
            except httpx.HTTPError as e:
                # A write that got no answer may still have happened, so it is never repeated blindly.
                if not reading and not isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout)):
                    raise AppError("uncertain", "Gmail did not answer, so the draft may or may not exist. Look in Drafts before trying again.", 502) from None
                if last:
                    raise AppError("network", "Gmail could not be reached. Check the internet connection.", 502) from None
                self._wait(attempt)
                continue
            if r.status_code == 200:
                try:
                    data = r.json()
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    raise AppError("gmail_error" if reading else "uncertain", "Gmail's answer could not be read.", 502)
                return data
            reason = _reason(r)
            if r.status_code == 401:
                if refreshed or last:
                    raise AppError("reconnect", "Gmail access has ended. Connect Gmail again in Settings.", 401)
                refreshed = True
                continue
            limited = r.status_code == 429 or (r.status_code == 403 and "ratelimit" in reason.lower().replace("_", "")) or (r.status_code == 403 and "quota" in reason.lower())
            if (limited or (reading and r.status_code >= 500)) and not last:
                self._wait(attempt, r.headers.get("retry-after", ""))
                continue
            if limited:
                raise AppError("rate_limit", "Gmail's usage limit was reached. Wait a minute and try again.", 429)
            if r.status_code == 403:
                raise AppError("reconnect", "Gmail did not allow this. Connect Gmail again and tick both permissions.", 403)
            if r.status_code == 404:
                raise AppError("not_found", "Gmail could not find this. It may have been deleted, or belong to another account.", 404)
            if r.status_code >= 500 and not reading:
                raise AppError("uncertain", "Gmail had a problem, so the draft may or may not exist. Look in Drafts before trying again.", 502)
            raise AppError("gmail_error", f"Gmail did not accept the request (code {r.status_code}).", 502)
        raise AppError("gmail_error", "Gmail did not answer.", 502)

    def _wait(self, attempt: int, asked: str = "") -> None:
        self._sleep(min(15.0, float(asked)) if re.fullmatch(r"\d+(\.\d+)?", asked) else 0.6 * 2 ** attempt + random.random() * 0.4)

    # ---- the permitted calls ---------------------------------------------------------------------------------------

    def address(self) -> str:
        return str(self._call("GET", "/profile").get("emailAddress", "")).lower()

    def thread(self, thread_id: str) -> dict:
        return self._call("GET", f"/threads/{thread_id}", params={"format": "full"})

    def thread_of(self, message_id: str) -> str:
        return str(self._call("GET", f"/messages/{message_id}", params={"format": "minimal"}).get("threadId", ""))

    def attachment(self, message_id: str, attachment_id: str) -> str:
        return str(self._call("GET", f"/messages/{message_id}/attachments/{attachment_id}").get("data", ""))

    def drafts_in(self, thread_id: str) -> list[dict]:
        """Drafts that belong to one conversation. Gmail has no direct way to ask, so the list of drafts is read."""
        out, page = [], None
        for _ in range(10):
            d = self._call("GET", "/drafts", params={"maxResults": 500, **({"pageToken": page} if page else {})})
            out += [x for x in d.get("drafts", []) if (x.get("message") or {}).get("threadId") == thread_id]
            page = d.get("nextPageToken")
            if not page:
                return out
        raise AppError("too_many_drafts", "There are too many drafts in Gmail to check for an existing one. Write this reply in Gmail.", 409)

    def draft(self, draft_id: str) -> dict:
        return self._call("GET", f"/drafts/{draft_id}", params={"format": "full"})

    def create_draft(self, raw: str, thread_id: str) -> dict:
        return self._call("POST", "/drafts", body={"message": {"raw": raw, "threadId": thread_id}})

    def update_draft(self, draft_id: str, raw: str, thread_id: str) -> dict:
        return self._call("PUT", f"/drafts/{draft_id}", body={"id": draft_id, "message": {"raw": raw, "threadId": thread_id}})


def _reason(r: httpx.Response) -> str:
    try:
        e = r.json().get("error") or {}
        return " ".join([str(e.get("status", "")), *(str(x.get("reason", "")) for x in e.get("errors", []) or []), *(str(x.get("reason", "")) for x in e.get("details", []) or [])])
    except (ValueError, AttributeError, TypeError):
        return ""
