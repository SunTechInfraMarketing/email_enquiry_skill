"""The HTTP interface for the Chrome extension. Listens on this computer only.

Any web page can send requests to a local port, so every call is checked: the Host (against DNS rebinding),
the Origin (only the paired extension) and a token that only the paired extension has.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import logging
import re
import secrets as random_
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import __version__, secrets
from .errors import AppError
from .service import Service

log = logging.getLogger("enquiry_mail")
BODY_LIMIT, FILES_LIMIT = 1_000_000, 60_000_000
CODE_LIFETIME, CODE_TRIES = 600, 5
OPEN = {"/health", "/v1/pair", "/oauth/callback"}  # no token needed; each has its own protection
EXTENSION = re.compile(r"chrome-extension://[a-p]{32}")


# ---- pairing -----------------------------------------------------------------------------------------------------

def new_pairing_code(folder: Path, clock=time.time) -> str:
    """A code for the person to type into the extension. Only its hash is stored."""
    code = f"{random_.randbelow(10**8):08}"
    salt = random_.token_hex(16)
    (folder / "pairing.json").write_text(json.dumps({"salt": salt, "hash": _hash(salt + code), "expires": clock() + CODE_LIFETIME, "tries": 0}), encoding="utf-8")
    return code


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def pair(service: Service, code: str, origin: str, clock=time.time) -> str:
    """Swaps a code for a token. A code works once, and stops after five wrong tries."""
    path = service.folder / "pairing.json"
    wrong = AppError("pairing", "This code is wrong or has expired. Get a new one from Enquiry Mail on this computer.", 403)
    with service._lock:
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise wrong from None
        if d["expires"] < clock() or d["tries"] >= CODE_TRIES:
            path.unlink(missing_ok=True)
            raise wrong
        if not hmac.compare_digest(_hash(d["salt"] + re.sub(r"\D", "", code)), d["hash"]):
            path.write_text(json.dumps({**d, "tries": d["tries"] + 1}), encoding="utf-8")
            raise wrong
        path.unlink(missing_ok=True)
        token = random_.token_urlsafe(32)
        secrets.put("pairing_token_hash", _hash(token))
        service._save({"extension_origin": origin})
    service.store.log("extension_paired")
    return token


# ---- request checks ------------------------------------------------------------------------------------------------

class Guard:
    """Runs before any route. Written as plain ASGI so that oversized bodies are refused while they arrive."""

    def __init__(self, app, service: Service, port: int):
        self.app, self.service = app, service
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send) if scope["type"] == "lifespan" else None
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        path, origin = scope["path"], headers.get("origin", "")
        problem = None
        if headers.get("host", "") not in self.hosts:
            problem = ("host", "Wrong address.", 421)
        elif path == "/v1/pair":
            if not EXTENSION.fullmatch(origin):
                problem = ("origin", "Only the Enquiry Mail extension can connect.", 403)
        elif origin and origin != self.service.settings.extension_origin:
            problem = ("origin", "Only the paired extension can use this.", 403)
        elif path not in OPEN and not await run_in_threadpool(self._token_ok, headers.get("authorization", "")):
            problem = ("pairing", "This extension is not paired with Enquiry Mail. Pair it in Settings.", 401)
        limit = FILES_LIMIT if path == "/v1/analyses/page" else BODY_LIMIT
        length = headers.get("content-length", "0")
        if not problem and (not length.isdigit() or int(length) > limit):
            problem = ("too_large", "This is too large to check at once. Add fewer files.", 413)
        if problem:
            return await JSONResponse({"error": {"kind": problem[0], "message": problem[1]}}, problem[2])(scope, receive, send)
        body, more = bytearray(), True
        while more:  # read here, so that a body sent without a length is also limited
            m = await receive()
            if m["type"] != "http.request":
                return None
            body += m.get("body", b"")
            more = m.get("more_body", False)
            if len(body) > limit:
                return await JSONResponse({"error": {"kind": "too_large", "message": "This is too large to check at once. Add fewer files."}}, 413)(scope, receive, send)
        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        started = False

        async def safe(m):
            nonlocal started
            started = True
            if m["type"] == "http.response.start":
                m["headers"] = [*m.get("headers", []), (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"), (b"cross-origin-resource-policy", b"same-origin")]
            await send(m)
        try:
            await self.app(scope, replay, safe)
        except Exception as e:  # noqa: BLE001 - left alone, the web server would write its message, which may hold email text, to the log
            log.error("request failed: %s", type(e).__name__)
            if not started:
                await JSONResponse({"error": {"kind": "internal", "message": "Something went wrong. Try again."}}, 500)(scope, receive, safe)

    @staticmethod
    def _token_ok(header: str) -> bool:
        saved = secrets.get("pairing_token_hash")
        return bool(saved) and header.startswith("Bearer ") and hmac.compare_digest(_hash(header[7:]), saved)


# ---- request bodies --------------------------------------------------------------------------------------------------

ID = Field(default="", max_length=128, pattern=r"^[\w-]*$")


class Body(BaseModel, extra="forbid"):
    pass


class PairBody(Body):
    code: str = Field(max_length=20)


class KeyBody(Body):
    value: str = Field(max_length=400)


class ClientBody(Body):
    file: str = Field(max_length=10_000)


class ChecklistBody(Body):
    text: str = Field(min_length=1, max_length=60_000)  # names of items only: a shared file must not bring search patterns along


class ThreadBody(Body):
    thread_id: str = ID
    message_id: str = ID
    choice: str = ID
    force: bool = False
    automatic: bool = False


class PageMessage(Body):
    id: str = Field(default="", max_length=128)
    from_name: str = Field(default="", max_length=300)
    from_email: str = Field(default="", max_length=320)
    date: str = Field(default="", max_length=100)
    text: str = Field(default="", max_length=300_000)


class PageFile(Body):
    filename: str = Field(max_length=300)
    mime_type: str = Field(default="", max_length=200)
    data_b64: str


class PageBody(Body):
    subject: str = Field(default="", max_length=1000)
    account: str = Field(default="", max_length=320)
    thread_id: str = ID
    messages: list[PageMessage] = Field(max_length=300)
    files: list[PageFile] = Field(default_factory=list, max_length=20)
    unopened: list[str] = Field(default_factory=list, max_length=60)
    gaps: list[str] = Field(default_factory=list, max_length=10)
    unread_messages: bool = False
    choice: str = ID
    force: bool = False
    automatic: bool = False


class ReviewBody(Body):
    field_id: str = Field(max_length=100)
    decision: Literal["found", "not_applicable", "missing"]
    value: str = Field(default="", max_length=300)


class ReplyBody(Body):
    selected: list[str] | None = Field(default=None, max_length=300)
    mode: Literal["", "auto", "template", "ai"] = ""
    language: Literal["", "en", "hi"] = ""


class TextBody(Body):
    text: str = Field(max_length=50_000)


class Replace(Body):
    draft_id: str = Field(max_length=128, pattern=r"^[\w-]+$")
    message_id: str = Field(max_length=128, pattern=r"^[\w-]+$")


class DraftBody(TextBody):
    approved: bool
    overruled: list[str] = Field(default_factory=list, max_length=20)
    reply_all: bool = False
    replace: Replace | None = None


# ---- the app -----------------------------------------------------------------------------------------------------------

def create_app(service: Service, port: int) -> FastAPI:
    app = FastAPI(title="Enquiry Mail", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Guard, service=service, port=port)

    @app.exception_handler(AppError)
    async def known(_: Request, e: AppError):
        return JSONResponse({"error": {"kind": e.kind, "message": e.message, **e.details}}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        # The default answer repeats the input, which may be an email or a key.
        where = ".".join(str(x) for x in (e.errors()[0].get("loc") or ())[1:3]) if e.errors() else ""
        return JSONResponse({"error": {"kind": "invalid", "message": f"The request was not valid{f' ({where})' if where else ''}."}}, 422)

    @app.get("/health")
    def health(nonce: str = Query(default="", pattern=r"^[0-9a-f]{0,64}$")):
        """With a nonce it also proves that this is the service the extension was paired with, before the extension sends anything."""
        out, saved = {"app": "enquiry-mail", "version": __version__}, secrets.get("pairing_token_hash") if nonce else ""
        return {**out, "proof": hmac.new(bytes.fromhex(saved), nonce.encode(), "sha256").hexdigest()} if saved else out

    @app.post("/v1/pair")
    def pair_(body: PairBody, request: Request):
        return {"token": pair(service, body.code, request.headers["origin"])}

    @app.get("/v1/status")
    def status():
        return {**service.status(), "version": __version__}

    @app.patch("/v1/settings")
    def settings(body: dict):
        return service.update_settings(body)

    @app.put("/v1/keys/{name}")
    def key(name: str, body: KeyBody):
        return service.set_key(name, body.value)

    @app.post("/v1/ai/test")
    def test_ai():
        return service.test_ai()

    @app.get("/v1/checklist")
    def checklist():
        return service.checklist_view()

    @app.put("/v1/checklist")
    def save_checklist(body: ChecklistBody):
        return service.save_checklist(body.text)

    @app.delete("/v1/checklist")
    def reset_checklist():
        return service.reset_checklist()

    @app.get("/v1/templates")
    def templates():
        return service.templates

    @app.put("/v1/templates")
    def save_templates(body: dict):
        return service.save_templates(body)

    @app.delete("/v1/templates")
    def reset_templates():
        return service.reset_templates()

    @app.put("/v1/gmail/client")
    def gmail_client(body: ClientBody):
        return service.set_google_client(body.file)

    @app.post("/v1/gmail/connect")
    def connect():
        return {"url": service.oauth.start()}

    @app.post("/v1/gmail/disconnect")
    def disconnect():
        return service.disconnect_gmail()

    @app.get("/oauth/callback")
    def callback(state: str = Query("", max_length=200), code: str = Query("", max_length=2000), error: str = Query("", max_length=200)):
        try:
            if error or not code:
                raise AppError("oauth", "Gmail was not connected. Start again from Settings." if error != "access_denied" else "You did not allow access, so Gmail was not connected.")
            return _page("Gmail is connected", f"Connected as {service.finish_google(state, code)}. You can close this tab.")
        except AppError as e:
            return _page("Gmail was not connected", e.message, 400)

    @app.post("/v1/analyses")
    def analyse(body: ThreadBody):
        return service.view(service.analyse_thread(**body.model_dump()))

    @app.post("/v1/analyses/page")
    def analyse_page(body: PageBody):
        return service.view(service.analyse_page(**body.model_dump()))

    @app.get("/v1/analyses/{record_id}")
    def analysis(record_id: str, wait: float = Query(0, ge=0, le=20)):
        r = service.record(record_id)
        r.done.wait(wait)
        return service.view(r)

    @app.post("/v1/analyses/{record_id}/review")
    def review(record_id: str, body: ReviewBody):
        return service.review(record_id, body.field_id, body.decision, body.value)

    @app.post("/v1/analyses/{record_id}/reply")
    def reply(record_id: str, body: ReplyBody):
        return service.write_reply(record_id, body.selected, body.mode, body.language).model_dump()

    @app.post("/v1/analyses/{record_id}/check-reply")
    def check_reply(record_id: str, body: TextBody):
        return {"issues": service.check_reply(record_id, body.text)}

    @app.post("/v1/analyses/{record_id}/draft")
    def draft(record_id: str, body: DraftBody):
        return service.save_draft(record_id, **{**body.model_dump(), "replace": body.replace.model_dump() if body.replace else None})

    @app.get("/v1/usage")
    def usage():
        return service.store.usage()

    @app.get("/v1/activity")
    def activity():
        return {"events": service.store.events()}

    @app.delete("/v1/data")
    def delete_data():
        service.delete_data()
        return {"deleted": True}

    return app


def _page(title: str, text: str, status: int = 200) -> HTMLResponse:
    body = f"<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(title)}</title><style>body{{font:16px system-ui;max-width:32rem;margin:15vh auto;padding:0 1rem}}</style><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>"
    return HTMLResponse(body, status, {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", "Referrer-Policy": "no-referrer"})
