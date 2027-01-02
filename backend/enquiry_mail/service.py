"""Everything Enquiry Mail can do. The Chrome extension (api.py) and AI clients (mcp_server.py) both call this."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx

from . import checklist as C
from . import config, extract, secrets
from .engine import ai, assessment, reply, rules
from .errors import AppError
from .gmail import drafts, parse
from .gmail.client import Gmail
from .gmail.oauth import OAuth, read_client_file
from .models import Assessment, Conversation, Document, Message, Reply, State
from .providers import MODELS, Provider, ProviderError, cost_usd, create
from .storage import Store

log = logging.getLogger("enquiry_mail")
KEEP_SECONDS = 24 * 3600  # assessments hold email text, so they stay in memory and expire
MAX_RECORDS = 200
MAX_PICTURES = 12_000_000  # all scans sent in one request
# A person may overrule most warnings about their own wording, but not these.
MAX_TEXT = 1_000_000  # characters from all files of one conversation
NEVER_OVERRULED = {"false_complete", "leftover", "empty"}


@dataclass
class Record:
    id: str
    key: tuple
    automatic: bool
    created: float
    status: str = "running"  # running | done | failed
    stage: str = "Opening the conversation"
    error: AppError | None = None
    fingerprint: str = ""
    reused: bool = False
    assessment: Assessment | None = None
    conversation: Conversation | None = None
    recipient: dict = field(default_factory=dict)
    last_message_id: str = ""
    done: threading.Event = field(default_factory=threading.Event)
    seen_texts: set[str] = field(default_factory=set)  # replies written or checked for this conversation, as hashes


def _mark(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()


class Service:
    def __init__(self, folder: Path | None = None, *, port: int = config.PORT, http: httpx.Client | None = None, provider_factory: Callable[[str, str], Provider] = create,
                 isolated: bool = True, clock=time.time, sleep=time.sleep):
        self.folder = folder or config.data_dir()
        self.settings = config.load(self.folder)
        self.store = Store(self.folder / "records.sqlite3", clock, self.settings.keep_days)
        self._clock, self._isolated, self._create = clock, isolated, provider_factory
        self._redirect = f"http://127.0.0.1:{port}/oauth/callback"
        self._http = http
        self.oauth = OAuth(self.settings.google_client_id, self._redirect, client=http, clock=clock)
        self.gmail = Gmail(self.oauth.token, client=http, sleep=sleep)
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(2, thread_name_prefix="analysis")
        self._records: dict[str, Record] = {}
        self._latest: dict[tuple, Record] = {}
        self._load_definitions()
        self._stamp = self._files_stamp()

    def _files_stamp(self) -> tuple:
        paths = [self.folder / f"{n}.json" for n in ("settings", "checklist", "reply_templates")]
        return tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in paths)

    def _refresh(self) -> None:
        """Picks up changes made by another process: the MCP server and the extension's service run side by side."""
        with self._lock:
            stamp = self._files_stamp()
            if stamp == self._stamp:
                return
            self._stamp = stamp
            account = self.settings.account
            self.settings = config.load(self.folder)
            self.oauth.client_id = self.settings.google_client_id
            self._load_definitions()
            self._latest.clear()
            if self.settings.account != account:
                self._records.clear()

    # ---- checklist and templates ---------------------------------------------------------------------------------

    def _load_definitions(self) -> None:
        self.definition_problem = ""
        for name, read in (("checklist", self._read_checklist), ("reply_templates", self._read_templates)):
            own = self.folder / f"{name}.json"
            try:
                read(own if own.exists() else config.PACKAGED / f"{name}.json")
            except (ValueError, OSError):
                if not own.exists():
                    raise
                self.definition_problem = "Your saved checklists or replies could not be read, so the standard ones are used. Save them again in Settings."
                read(config.PACKAGED / f"{name}.json")

    def _read_checklist(self, path: Path) -> None:
        self.checklists = C.parse(json.loads(path.read_text(encoding="utf-8")))

    def _read_templates(self, path: Path) -> None:
        self.templates = reply.validate_templates(json.loads(path.read_text(encoding="utf-8")), self.checklists)

    def checklist_view(self) -> dict:
        return {**C.public_view(self.checklists), "custom": (self.folder / "checklist.json").exists()}

    def save_checklist(self, text: str) -> dict:
        try:
            raw, notes = C.from_legacy_text(text, C.load(config.PACKAGED / "checklist.json"))
            parsed = C.parse(raw)
        except C.ChecklistError as e:
            raise AppError("checklist", str(e), 422) from None
        with self._lock:
            config.write_json(self.folder / "checklist.json", raw)
            self.checklists = parsed
            self._latest.clear()
        self.store.log("checklist_changed", detail=parsed.version)
        return {**self.checklist_view(), "notes": notes}

    def reset_checklist(self) -> dict:
        (self.folder / "checklist.json").unlink(missing_ok=True)
        with self._lock:
            self._load_definitions()
            self._latest.clear()
        self.store.log("checklist_changed", detail="standard")
        return self.checklist_view()

    def save_templates(self, templates: dict) -> dict:
        try:
            self.templates = reply.validate_templates(templates, self.checklists)
        except reply.ReplyError as e:
            raise AppError("templates", str(e), 422) from None
        config.write_json(self.folder / "reply_templates.json", self.templates)
        self.store.log("templates_changed")
        return self.templates

    def reset_templates(self) -> dict:
        (self.folder / "reply_templates.json").unlink(missing_ok=True)
        self._load_definitions()
        return self.templates

    # ---- settings, keys and the Google account -----------------------------------------------------------------------

    def status(self) -> dict:
        self._refresh()
        s = self.settings
        m = MODELS[s.model]
        return {"settings": s.model_dump(include=config.EDITABLE), "models": [{"id": x.id, "label": x.label, "provider": x.provider, "input_usd": x.input_usd, "output_usd": x.output_usd} for x in MODELS.values()],
                "keys": {k: bool(secrets.get(k)) for k in secrets.API_KEYS}, "ai_ready": s.use_ai and bool(secrets.get(f"{m.provider}_api_key")),
                "gmail": {"client": bool(s.google_client_id), "connected": self.oauth.connected, "account": s.account},
                "checklist_version": self.checklists.version, "problem": self.definition_problem, "checklists": [{"id": c.id, "label": c.label} for c in self.checklists.checklists]}

    def update_settings(self, changes: dict) -> dict:
        if unknown := set(changes) - config.EDITABLE:
            raise AppError("settings", f"Unknown setting: {sorted(unknown)[0][:40]}.", 422)
        self._save(changes)
        self.store.keep(self.settings.keep_days)
        self.store.log("settings_changed", detail=", ".join(sorted(changes)))
        return self.status()

    def _save(self, changes: dict) -> None:
        with self._lock:
            try:
                new = config.Settings.model_validate({**self.settings.model_dump(), **changes})
            except ValueError as e:
                first = getattr(e, "errors", lambda: [{}])()[0]
                raise AppError("settings", str(first.get("msg", "This setting is not valid.")).removeprefix("Value error, "), 422) from None
            config.write_json(self.folder / "settings.json", new.model_dump())
            self.settings = new
            self._stamp = self._files_stamp()

    def set_key(self, name: str, value: str) -> dict:
        if name not in secrets.API_KEYS:
            raise AppError("settings", "Unknown key.", 404)
        value = value.strip()
        if value:
            if not 20 <= len(value) <= 400 or not value.isascii() or any(c.isspace() for c in value):
                raise AppError("settings", "This does not look like an API key.", 422)
            secrets.put(name, value)
        else:
            secrets.delete(name)
        self.store.log("key_saved" if value else "key_removed", detail=name)
        return self.status()

    def set_google_client(self, text: str) -> dict:
        client_id, secret = read_client_file(text)
        if self.oauth.connected and client_id != self.settings.google_client_id:
            self.disconnect_gmail()
        if secret:
            secrets.put("google_client_secret", secret)
        else:
            secrets.delete("google_client_secret")
        self._save({"google_client_id": client_id})
        self.oauth.client_id = client_id
        return self.status()

    def finish_google(self, state: str, code: str) -> str:
        self.oauth.finish(state, code)
        account = self.gmail.address()
        if account != self.settings.account:
            self.forget_assessments()
        self._save({"account": account})
        self.store.log("gmail_connected")
        return account

    def disconnect_gmail(self) -> dict:
        confirmed = self.oauth.disconnect()
        self._save({"account": ""})
        self.forget_assessments()
        self.store.log("gmail_disconnected")
        return {**self.status(), "revoked": confirmed}

    def forget_assessments(self) -> None:
        with self._lock:
            self._records.clear()
            self._latest.clear()

    def delete_data(self) -> None:
        """Assessments and records. Settings, keys and the Gmail connection stay."""
        self.forget_assessments()
        self.store.clear()

    def _provider(self) -> Provider | None:
        s = self.settings
        key = secrets.get(f"{MODELS[s.model].provider}_api_key") if s.use_ai else ""
        return self._create(s.model, key) if key else None

    def test_ai(self) -> dict:
        """One real call with an invented email, to show that the key and model work."""
        provider = self._provider()
        if provider is None:
            raise AppError("no_key", "Turn on “Use AI” in Settings and save a key first.")
        sample = Conversation(thread_id="test", subject="Piling enquiry", messages=[Message(id="m1", from_name="Test", text="Please quote for 40 bored piles, 600 mm diameter and 15 m deep, at our site in Pune.")])
        try:
            x, usage = ai.extract(sample, self.checklists, provider)
        except ProviderError as e:
            raise AppError("ai", e.message, 502) from None
        cost = self._count("test", provider.model, usage)
        return {"ok": x.is_enquiry and bool(x.claims), "model": provider.model, "cost_usd": cost}

    def _our_domains(self) -> set[str]:
        return set(self.settings.our_domains)

    # ---- analysis ----------------------------------------------------------------------------------------------------

    def analyse_thread(self, *, thread_id: str = "", message_id: str = "", choice: str = "", force: bool = False, automatic: bool = False) -> Record:
        self._refresh()
        self._check_choice(choice)
        if not thread_id and not message_id:
            raise AppError("no_conversation", "Open a conversation first.")
        if not self.oauth.connected:
            raise AppError("not_connected", "Gmail is not connected. Connect it in Settings.", 401)

        def work(r: Record) -> None:
            real = thread_id or self.gmail.thread_of(message_id)
            thread = self.gmail.thread(real)
            account = self.settings.account
            conv, files = parse.build_conversation(thread, account, self._our_domains())
            if not conv.messages:
                raise AppError("not_found", "This conversation has no messages to check.", 404)
            r.recipient = drafts.recipients(thread, account, self._our_domains())
            r.last_message_id = conv.messages[-1].id
            self._run(r, conv, [m.id for m in conv.messages], lambda: self._read_files(files), force)
        return self._start(("thread", thread_id or message_id, choice), work, automatic)

    def analyse_page(self, *, subject: str, messages: list[dict], files: list[dict], account: str = "", thread_id: str = "", gaps: list[str] = (), unopened: list[str] = (),
                     unread_messages: bool = False, choice: str = "", force: bool = False, automatic: bool = False, source: str = "gmail_page") -> Record:
        """For text read from the Gmail page, or pasted, when Gmail is not connected."""
        self._refresh()
        self._check_choice(choice)
        if not any(str(m.get("text", "")).strip() for m in messages):
            raise AppError("empty", "No email text was found.")

        def work(r: Record) -> None:
            conv = Conversation(thread_id=thread_id, account=account, subject=subject[:500], source=source, unread_messages=unread_messages, gaps=[str(g)[:300] for g in gaps][:10])
            if unread_messages and not conv.gaps:
                conv.gaps.append("Some messages in this conversation were not read.")
            parts = []
            for n, m in enumerate(messages, 1):
                split = parse.split_body(str(m.get("text", ""))[:parse.MAX_BODY])
                address = str(m.get("from_email", "")).lower()[:200]
                conv.messages.append(Message(id=str(m.get("id") or f"m{n}")[:128], from_name=str(m.get("from_name", ""))[:200], from_email=address, date=str(m.get("date", ""))[:60], subject=subject[:500],
                                             text=split["own"], signature=split["signature"], ours=parse.is_ours(address, account, self._our_domains())))
                parts.append(split)
            parse.add_unseen(conv, parts, account, self._our_domains())
            conv.documents += [Document(id=f"u{n}", filename=str(name)[:200], status="link", reason="Not opened. Add the file here or connect Gmail.", document_type=extract.type_from_name(str(name)))
                               for n, name in enumerate(unopened[:40], 1)]
            mark = [m.id + hashlib.sha256(m.text.encode()).hexdigest() for m in conv.messages] + [str(f.get("filename")) + str(len(f.get("data_b64", ""))) for f in files] + list(conv.gaps)
            last = conv.messages[-1].id
            self._run(r, conv, mark, lambda: self._read_files([(last, {"filename": str(f.get("filename", "file"))[:200], "mime_type": str(f.get("mime_type", ""))[:100], "data": f.get("data_b64", ""),
                                                                       "attachment_id": "", "part_id": f"p{n}", "size": 0, "logo": False}) for n, f in enumerate(files)]), force)
        return self._start((source, thread_id or hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest(), choice), work, automatic)

    def _check_choice(self, choice: str) -> None:
        if choice and choice not in {c.id for c in self.checklists.checklists}:
            raise AppError("checklist", "That checklist does not exist.", 404)

    def _start(self, key: tuple, work: Callable[[Record], None], automatic: bool) -> Record:
        now = self._clock()
        with self._lock:
            for i in [i for i, r in self._records.items() if now - r.created > KEEP_SECONDS and r.status != "running"]:
                self._drop(i)
            running = next((r for r in self._records.values() if r.key == key and r.status == "running"), None)
            if running:
                return running  # two requests for one conversation share one check
            if len(self._records) >= MAX_RECORDS:
                self._drop(next((i for i, r in self._records.items() if r.status != "running"), next(iter(self._records))))
            r = Record(id=uuid.uuid4().hex, key=key, automatic=automatic, created=now)
            self._records[r.id] = r
        self._pool.submit(self._guard, r, work)
        return r

    def _drop(self, record_id: str) -> None:
        r = self._records.pop(record_id)
        if self._latest.get(r.key) is r:
            del self._latest[r.key]

    def _guard(self, r: Record, work: Callable[[Record], None]) -> None:
        try:
            work(r)
            r.status = "done"
        except AppError as e:
            r.status, r.error = "failed", e
        except Exception as e:  # noqa: BLE001 - the text of an unknown error may quote the email, so only its type is logged
            log.error("analysis failed: %s", type(e).__name__)
            r.status, r.error = "failed", AppError("internal", "Something went wrong while checking. Try again.", 500)
        finally:
            r.done.set()

    def _run(self, r: Record, conv: Conversation, marks: list[str], read_files: Callable[[], list[Document]], force: bool) -> None:
        provider = self._provider()
        r.fingerprint = hashlib.sha256(json.dumps([marks, self.checklists.version, self.settings.model if provider else "rules", r.key[2], sorted(self._our_domains())]).encode()).hexdigest()
        before = self._latest.get(r.key)
        if before and not force and before.fingerprint == r.fingerprint and (r.automatic or not before.assessment.engine.get("failed")):
            r.assessment, r.conversation, r.reused = before.assessment, before.conversation, True
            return
        r.stage = "Reading attachments"
        conv.documents += read_files()
        seen = [x for m in conv.messages if not m.ours or m.forwarded for x in parse.file_links(f"{m.text}\n{m.forwarded}")]
        conv.documents += [Document(id=f"link{n}", filename=u.split("/")[2], status="link", reason="A shared link. Open it yourself to check.") for n, u in enumerate(dict.fromkeys(seen), 1)]
        r.stage = "Checking the enquiry"
        x, engine, notice = self._extract(conv, r.key[2], provider, r.automatic)
        a = assessment.build(conv, x, self.checklists, engine, r.key[2])
        if notice:
            a.notices.insert(0, notice)
        for d in conv.documents:
            d.binary_b64 = None
        if before:
            self._keep_decisions(before, a)
        r.assessment, r.conversation = a, conv
        with self._lock:
            self._latest[r.key] = r
        self.store.log("checked", conv.thread_id, f"{engine['kind']}, {a.completeness.state if a.is_enquiry else 'not an enquiry'}")

    @staticmethod
    def _keep_decisions(before: Record, a: Assessment) -> None:
        """A person's decisions outlive a new check, unless a newer message says something about the item."""
        known = {m.id for m in before.conversation.messages}
        decisions = {State.VERIFIED: "found", State.NOT_APPLICABLE: "not_applicable", State.MISSING: "missing"}
        for old in before.assessment.findings:
            new = a.finding(old.field_id)
            if old.verified_by != "person" or not new:
                continue
            if any(e.message_id and e.message_id not in known for e in new.evidence):
                a.notices.append(f"Your earlier decision on \"{old.label}\" was not kept, because a newer message mentions it.")
                continue
            assessment.review(a, old.field_id, decisions[old.status], old.value)

    def _extract(self, conv: Conversation, choice: str, provider: Provider | None, automatic: bool):
        basic = lambda **more: (rules.extract(conv, self.checklists, choice), {"kind": "rules", "label": "Basic check", **more})  # noqa: E731
        if provider is None:
            return *basic(), ""
        if automatic and not choice and not rules.worth_sending(conv, self.checklists):
            return *basic(skipped=True), ""
        if self.store.calls_today() >= self.settings.daily_ai_calls:
            return *basic(failed="limit"), f"Today's limit of {self.settings.daily_ai_calls} AI requests was reached, so the basic check was used."
        total = 0
        for d in conv.documents:
            if d.binary_b64:
                total += len(d.binary_b64) * 3 // 4
                if total > MAX_PICTURES:
                    d.binary_b64 = None
        try:
            x, usage = ai.extract(conv, self.checklists, provider, choice)
        except ProviderError as e:
            return *basic(failed=e.kind), f"{e.message} The basic check was used instead."
        cost = self._count("check", provider.model, usage)
        return x, {"kind": "ai", "label": MODELS[provider.model].label.split(":")[0] if provider.model in MODELS else provider.model, "model": provider.model, "cost_usd": cost, **usage}, ""

    def _count(self, purpose: str, model: str, usage: dict) -> float:
        cost = cost_usd(model, usage["input_tokens"], usage["output_tokens"])
        if usage["calls"]:
            self.store.add_usage(purpose, model, usage["calls"], usage["input_tokens"], usage["output_tokens"], cost)
        return cost

    def _read_files(self, files: list[tuple[str, dict]]) -> list[Document]:
        def one(n: int, message_id: str, f: dict) -> Document:
            doc_id = f"{message_id}:{f['part_id'] or n}"
            if f["logo"]:
                return Document(id=doc_id, message_id=message_id, filename=f["filename"], mime_type=f["mime_type"], size=f["size"], status="ignored", reason="A small picture in the email, such as a logo.")
            if f["size"] > extract.MAX_BYTES:
                return Document(id=doc_id, message_id=message_id, filename=f["filename"], size=f["size"], document_type=extract.type_from_name(f["filename"]), reason=f"Larger than {extract.MAX_BYTES // 1_000_000} MB. Open it in Gmail.")
            try:
                data = f["data"] or (self.gmail.attachment(message_id, f["attachment_id"]) if f["attachment_id"] else "")
                raw = base64.b64decode(data.replace("-", "+").replace("_", "/") + "=" * (-len(data) % 4))
            except AppError as e:
                if e.kind == "reconnect":
                    raise
                return Document(id=doc_id, message_id=message_id, filename=f["filename"], size=f["size"], document_type=extract.type_from_name(f["filename"]), reason="This file could not be fetched from Gmail. Open it there.")
            except (binascii.Error, ValueError):
                raw = b""
            return extract.read(doc_id, message_id, f["filename"], f["mime_type"], raw, isolated=self._isolated)
        with ThreadPoolExecutor(3) as pool:
            read = list(pool.map(lambda x: one(x[0], *x[1]), enumerate(files[:60])))
        left = MAX_TEXT
        for d in read:
            kept = []
            for s in d.segments:
                left -= len(s.text)
                if left < 0:
                    d.status, d.reason = "partial", "There is too much text in these files to check all of it at once. Open this one in Gmail."
                    break
                kept.append(s)
            d.segments = kept
        return read + [
                Document(id=f"extra{n}", message_id=m, filename=f["filename"], reason="Too many files. Open this one in Gmail.") for n, (m, f) in enumerate(files[60:])]

    # ---- results -------------------------------------------------------------------------------------------------------

    def record(self, record_id: str) -> Record:
        r = self._records.get(record_id)
        if not r:
            raise AppError("expired", "This check is no longer held. Check the conversation again.", 404)
        return r

    def view(self, r: Record) -> dict:
        out = {"id": r.id, "status": r.status, "stage": r.stage, "reused": r.reused}
        if r.error:
            out["error"] = {"kind": r.error.kind, "message": r.error.message}
        if r.status == "done" and r.assessment:
            out |= {"assessment": r.assessment.model_dump(mode="json"), "recipient": r.recipient, "can_draft": bool(r.last_message_id),
                    "messages": [{"id": m.id, "from_name": m.from_name, "date": m.date, "ours": m.ours} for m in r.conversation.messages]}
        return out

    def _finished(self, record_id: str) -> Record:
        r = self.record(record_id)
        if r.status != "done":
            raise AppError("not_ready", "This check has not finished.", 409)
        return r

    def review(self, record_id: str, field_id: str, decision: str, value: str = "") -> dict:
        r = self._finished(record_id)
        f = r.assessment.finding(field_id)
        if not f:
            raise AppError("not_found", "That item is not in this check.", 404)
        if decision not in ("found", "not_applicable", "missing"):
            raise AppError("decision", "Unknown decision.", 422)
        if decision == "found" and not (value.strip() or f.value):
            raise AppError("value", "Enter what the customer said.", 422)
        with self._lock:
            assessment.review(r.assessment, field_id, decision, value)
        self.store.log("reviewed", r.conversation.thread_id, f"{field_id}: {decision}")
        return self.view(r)

    def write_reply(self, record_id: str, selected: list[str] | None = None, mode: str = "", language: str = "") -> Reply:
        self._refresh()
        r = self._finished(record_id)
        provider = self._provider()
        if provider and self.store.calls_today() >= self.settings.daily_ai_calls:
            provider = None
        try:
            out, usage = reply.compose(r.assessment, r.conversation, self.checklists, self.templates, selected=selected, mode=mode or self.settings.reply_mode, provider=provider,
                                       language=language or self.settings.reply_language)
        except reply.ReplyError as e:
            raise AppError("reply", str(e), 422) from None
        if provider:
            self._count("reply", provider.model, usage)
        r.seen_texts.add(_mark(out.text))
        self.store.log("reply_written", r.conversation.thread_id, f"{out.mode}, {out.kind}")
        return out

    def check_reply(self, record_id: str, text: str) -> list[dict]:
        r = self._finished(record_id)
        r.seen_texts.add(_mark(text))
        return self._issues(r, text)

    def _issues(self, r: Record, text: str) -> list[dict]:
        return [{**i.model_dump(), "can_overrule": i.severity == "warn" or i.code not in NEVER_OVERRULED} for i in reply.check_reply(text[:50_000], r.assessment, r.conversation, self.checklists, [])]

    def save_draft(self, record_id: str, text: str, *, approved: bool, overruled: list[str] = (), reply_all: bool = False, replace: dict | None = None, by: str = "person") -> dict:
        """Saves a reply as a Gmail draft. Needs a person's approval of this exact text. Nothing here can send it."""
        self._refresh()
        r = self._finished(record_id)
        if approved is not True:
            raise AppError("approval", "A person has to approve the reply first.", 403)
        if not r.last_message_id:
            raise AppError("not_connected", "Connect Gmail in Settings to save drafts.", 401)
        if r.conversation.account != self.settings.account:
            raise AppError("account", "This check belongs to another Gmail account. Check the conversation again.", 409)
        if _mark(text) not in r.seen_texts:  # a reply for one customer must never end up in the conversation of another
            raise AppError("unchecked", "This reply was not checked for this conversation. Read it again, then save it.", 409)
        stop = [i for i in self._issues(r, text) if i["severity"] == "block" and not (i["can_overrule"] and i["code"] in overruled)]
        if stop:
            raise AppError("needs_review", stop[0]["message"], 422, issues=stop)
        out = drafts.save(self.gmail, self.store, thread_id=r.conversation.thread_id, text=text, account=self.settings.account, our_domains=self._our_domains(),
                          seen_message_id=r.last_message_id, reply_all=reply_all, replace=replace)
        self.store.log("draft_saved" if out["created"] else "draft_kept" if not replace else "draft_replaced", r.conversation.thread_id, f"by {by}" + (f", overruled: {', '.join(sorted(overruled))}" if overruled else ""))
        return out
