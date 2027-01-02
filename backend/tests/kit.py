"""Shared test parts: invented conversations, and stand-ins for Gmail, Google sign-in, Gemini and the key store."""
import base64
import json
import re
from email import message_from_bytes, policy
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from keyring.backend import KeyringBackend

from enquiry_mail import checklist as C
from enquiry_mail.engine import assessment
from enquiry_mail.engine.evidence import Checker
from enquiry_mail.engine.facts import type_from_name
from enquiry_mail.engine.reply import validate_templates
from enquiry_mail.models import Claim, Conversation, Document, Evidence, Extraction, Message, Segment

DATA = Path(__file__).resolve().parents[2] / "data"
LISTS = C.load(DATA / "checklist.json")
TEMPLATES = validate_templates(json.loads((DATA / "reply_templates.json").read_text(encoding="utf-8")), LISTS)
US, THEM = "sales@contractor.example", "buyer@customer.example"


def message(text, n=1, ours=False, **k):
    return Message(id=f"m{n}", from_name="Ravi Shah", from_email=US if ours else THEM, text=text, ours=ours, date=f"2027-01-{n:02}", **k)


def conversation(*texts, documents=(), subject="Enquiry for piling work", **k):
    """Texts from the customer. One that starts with "@" is from us."""
    return Conversation(thread_id="t1", subject=subject, documents=list(documents), messages=[message(t.lstrip("@"), n, t.startswith("@")) for n, t in enumerate(texts, 1)], **k)


def document(name, *pages, status="read", message_id="m1", **k):
    return Document(id=name, message_id=message_id, filename=name, status=status, document_type=type_from_name(name), segments=[Segment(text=t, page=n) for n, t in enumerate(pages, 1)], **k)


def claim(item, value="", quote="", kind="stated", message_id="m1", file="", confidence=0.95, **k):
    e = [Evidence(source_type="attachment" if file else "email", message_id=message_id, attachment_id=file or None, filename=file or None, quote=quote)] if quote else []
    return Claim(item_id=item, claim=kind, value=value, confidence=confidence, evidence=e, **k)


def check(conv, c):
    return Checker(conv, items=LISTS.items([c.item_id.split(".")[0]])).check(LISTS.item(c.item_id), c)


def full(lists=("piling",), changes=None, **k):
    """An extraction that covers every client item, as not stated unless changed."""
    changes = {c.item_id: c for c in changes or []}
    return Extraction(is_enquiry=True, checklists=list(lists), contact_name="Ravi Shah", topic="piling work",
                      claims=[changes.get(i.id) or claim(i.id, kind="not_stated") for i in LISTS.items(lists) if not i.internal], **k)


def assess(conv, x, choice=""):
    return assessment.build(conv, x, LISTS, {}, choice)


def all_settled(a):
    """Marks every client item as found by a person."""
    for f in list(a.findings):
        if f.visibility == "client":
            assessment.review(a, f.field_id, "found", "given")
    return a


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.data = {}

    def get_password(self, service, name):
        return self.data.get((service, name))

    def set_password(self, service, name, value):
        self.data[(service, name)] = value

    def delete_password(self, service, name):
        del self.data[(service, name)]


def b64(data):
    return base64.urlsafe_b64encode(data if isinstance(data, bytes) else data.encode()).decode().rstrip("=")


class FakeGoogle:
    """Answers like Gmail, Google sign-in and Gemini. Records every request. Sending mail is a test failure."""

    def __init__(self):
        self.threads, self.drafts, self.files, self.calls, self.fail = {}, {}, {}, [], []
        self.account, self.scopes = US, "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose"
        self.valid_access, self.refresh_ok, self.issued, self.n = set(), True, 0, 0
        self.gemini = None  # a function from the request body to the answer
        self.http = httpx.Client(transport=httpx.MockTransport(self.handle))

    def add(self, thread_id, body, sender=f"Ravi Shah <{THEM}>", subject="Enquiry for piling work", html="", files=(), headers=None, labels=(), message_id=""):
        self.n += 1
        mid = message_id or f"msg{self.n:04}"
        h = {"From": sender, "To": self.account, "Subject": subject, "Message-ID": f"<{mid}@customer.example>", **(headers or {})}
        parts = [{"partId": "0", "mimeType": "text/plain", "filename": "", "headers": [], "body": {"data": b64(body)}}] if body else []
        if html:
            parts.append({"partId": "1", "mimeType": "text/html", "filename": "", "headers": [], "body": {"data": b64(html)}})
        for k, f in enumerate(files, 2):
            aid = f"att{self.n}_{k}"
            self.files[aid] = f["data"]
            parts.append({"partId": str(k), "mimeType": f.get("mime", "application/octet-stream"), "filename": f["name"], "headers": [{"name": a, "value": b} for a, b in f.get("headers", {}).items()],
                          "body": {"attachmentId": aid, "size": len(f["data"])}})
        m = {"id": mid, "threadId": thread_id, "labelIds": list(labels), "internalDate": str(1_798_000_000_000 + self.n * 60_000),
             "payload": {"mimeType": "multipart/mixed", "filename": "", "headers": [{"name": a, "value": b} for a, b in h.items()], "body": {}, "parts": parts}}
        self.threads.setdefault(thread_id, {"id": thread_id, "messages": []})["messages"].append(m)
        return mid

    def _save(self, draft_id, body):
        self.n += 1
        raw = base64.urlsafe_b64decode(body["message"]["raw"])
        parsed, thread_id, mid = message_from_bytes(raw, policy=policy.default), body["message"]["threadId"], f"dm{self.n:04}"
        text = parsed.get_body().get_content()
        m = {"id": mid, "threadId": thread_id, "labelIds": ["DRAFT"], "internalDate": str(1_798_000_000_000 + self.n * 60_000), "parsed": parsed, "raw": raw,
             "payload": {"mimeType": "text/plain", "filename": "", "headers": [{"name": k, "value": str(v)} for k, v in parsed.items()], "body": {"data": b64(text)}}}
        self.drafts[draft_id] = {"id": draft_id, "message": m}
        return self._json({"id": draft_id, "message": {"id": mid, "threadId": thread_id, "labelIds": ["DRAFT"]}})

    @staticmethod
    def _json(d, code=200, headers=None):
        return httpx.Response(code, json=d, headers=headers)

    def handle(self, r):
        path = r.url.path
        self.calls.append((r.method, r.url.host, path))
        if self.fail:
            step = self.fail.pop(0)
            if isinstance(step, Exception):
                raise step
            if step is not None:
                return step(r) if callable(step) else step
        if r.url.host == "generativelanguage.googleapis.com":
            answer = self.gemini(json.loads(r.content))
            return answer if isinstance(answer, httpx.Response) else gemini_answer(answer)
        if r.url.host == "oauth2.googleapis.com":
            form = {k: v[0] for k, v in parse_qs(r.content.decode()).items()}
            self.last_form = form
            if path == "/revoke":
                return self._json({})
            if form["grant_type"] == "refresh_token" and not self.refresh_ok:
                return self._json({"error": "invalid_grant"}, 400)
            self.issued += 1
            access = f"access-{self.issued}"
            self.valid_access = {access}
            return self._json({"access_token": access, "expires_in": 3600, "scope": self.scopes, **({"refresh_token": "refresh-1"} if form["grant_type"] == "authorization_code" else {})})
        assert r.url.host == "gmail.googleapis.com"
        assert "send" not in path and r.method in ("GET", "POST", "PUT"), f"forbidden call: {r.method} {path}"
        if r.headers.get("authorization", "").removeprefix("Bearer ") not in self.valid_access:
            return self._json({"error": {"code": 401, "status": "UNAUTHENTICATED"}}, 401)
        p = path.removeprefix("/gmail/v1/users/me")
        if p == "/profile":
            return self._json({"emailAddress": self.account})
        if m := re.fullmatch(r"/threads/(\w+)", p):
            t = self.threads.get(m[1])
            if not t:
                return self._json({"error": {"code": 404}}, 404)
            return self._json({"id": t["id"], "messages": t["messages"] + [{k: v for k, v in d["message"].items() if k not in ("parsed", "raw")} for d in self.drafts.values() if d["message"]["threadId"] == m[1]]})
        if m := re.fullmatch(r"/messages/(\w+)", p):
            t = next((t for t in self.threads.values() if any(x["id"] == m[1] for x in t["messages"])), None)
            return self._json({"id": m[1], "threadId": t["id"]}) if t else self._json({"error": {"code": 404}}, 404)
        if m := re.fullmatch(r"/messages/\w+/attachments/(\w+)", p):
            return self._json({"data": b64(self.files[m[1]]), "size": len(self.files[m[1]])})
        if p == "/drafts" and r.method == "GET":
            return self._json({"drafts": [{"id": d["id"], "message": {"id": d["message"]["id"], "threadId": d["message"]["threadId"]}} for d in self.drafts.values()]})
        if p == "/drafts":
            return self._save(f"r{len(self.drafts) + 1}", json.loads(r.content))
        if m := re.fullmatch(r"/drafts/(\w+)", p):
            if m[1] not in self.drafts:
                return self._json({"error": {"code": 404}}, 404)
            if r.method == "PUT":
                return self._save(m[1], json.loads(r.content))
            d = self.drafts[m[1]]
            return self._json({"id": m[1], "message": {k: v for k, v in d["message"].items() if k not in ("parsed", "raw")}})
        raise AssertionError(f"unexpected call: {r.method} {path}")


def gemini_answer(data, reason="STOP"):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"finishReason": reason, "content": {"parts": [{"text": text}]}}], "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 200}})


def query(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
