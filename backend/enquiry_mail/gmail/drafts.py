"""Creates and updates reply drafts. Never sends, and never replaces a draft without being told which one."""
from __future__ import annotations

import base64
import hashlib
import re
import threading
from collections import defaultdict
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import getaddresses, parseaddr

from ..errors import AppError
from ..storage import Store
from . import parse
from .client import Gmail

# Python breaks message IDs longer than a default line, and the reply would then fall out of its conversation.
_POLICY = SMTP.clone(max_line_length=990)
_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


def content_hash(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", text).strip().encode()).hexdigest()


def _live(thread: dict) -> list[dict]:
    messages = [m for m in thread.get("messages", []) if "DRAFT" not in (m.get("labelIds") or [])]
    return sorted(messages, key=lambda m: int(m.get("internalDate") or 0))


def recipients(thread: dict, account: str, our_domains: set[str]) -> dict:
    """Who a reply goes to: the newest message that is not ours. Shown to the person before a draft is made."""
    for m in reversed(_live(thread)):
        h = parse.headers_of(m)
        sender, reply_to = parseaddr(h.get("from", "")), parseaddr(h.get("reply-to", ""))
        if not sender[1] or parse.is_ours(sender[1], account, our_domains):
            continue
        to = reply_to if "@" in reply_to[1] else sender
        others = [a for _, a in getaddresses([h.get("to", ""), h.get("cc", "")]) if "@" in a and a.lower() not in {account.lower(), to[1].lower()}]
        differs = to[1].lower().rsplit("@", 1)[-1] != sender[1].lower().rsplit("@", 1)[-1]
        return {"to": to[1], "to_name": sender[0] if to is sender else reply_to[0], "cc": list(dict.fromkeys(others))[:30], "message_id": m["id"],
                "warning": f"Replies go to {to[1]}, but the email came from {sender[1]}. Check that this is right." if differs else ""}
    return {"to": "", "to_name": "", "cc": [], "message_id": "", "warning": "No customer address was found. Add one in the draft."}


def build_raw(thread: dict, to: dict, text: str, account: str, reply_all: bool) -> str:
    live = _live(thread)
    answered = next((m for m in live if m["id"] == to["message_id"]), live[-1])
    h = parse.headers_of(answered)
    m = EmailMessage(policy=_POLICY)
    subject = re.sub(r"[\r\n]+\s*", " ", h.get("subject", "")).strip()
    m["Subject"] = subject if re.match(r"(?i)re\s*:", subject) else f"Re: {subject}"
    m["From"] = account
    if to["to"]:
        m["To"] = _address(to["to_name"], to["to"])
    if reply_all and to["cc"]:
        m["Cc"] = [_address("", a) for a in to["cc"]]
    ids = [x for x in re.findall(r"<[^<>\s]{1,900}>", h.get("references", "") or h.get("in-reply-to", ""))]
    own = re.search(r"<[^<>\s]{1,900}>", h.get("message-id", ""))
    if own:
        m["In-Reply-To"] = own.group(0)
        ids.append(own.group(0))
    if ids:
        m["References"] = " ".join(list(dict.fromkeys(ids))[-20:])
    m.set_content(text.replace("\r\n", "\n"))
    return base64.urlsafe_b64encode(m.as_bytes()).decode()


def _address(name: str, address: str) -> Address:
    try:
        return Address(display_name=re.sub(r"[\x00-\x1f]", "", name)[:100], addr_spec=address)
    except (ValueError, IndexError, HeaderParseError):
        raise AppError("bad_address", "The customer's email address is not valid. Write this reply in Gmail.", 422) from None


def _describe(gmail: Gmail, store: Store, d: dict) -> dict:
    """What the person needs to decide about an existing draft."""
    full = gmail.draft(d["id"])
    message = full.get("message") or {}
    text = parse.body_of(message)[0]
    record = store.draft(d["id"])
    return {"draft_id": d["id"], "message_id": message.get("id", ""), "preview": text[:300], "hash": content_hash(text), "has_attachments": bool(parse.attachments_of(message)),
            "ours": bool(record), "unchanged": bool(record) and record["message_id"] == message.get("id", "")}


def save(gmail: Gmail, store: Store, *, thread_id: str, text: str, account: str, our_domains: set[str], seen_message_id: str,
         reply_all: bool = False, replace: dict | None = None) -> dict:
    """Creates a draft in the conversation. `replace` = {draft_id, message_id} updates exactly that version of a draft."""
    if not text.strip():
        raise AppError("empty", "The reply is empty.")
    with _locks[thread_id]:
        thread = gmail.thread(thread_id)
        live = _live(thread)
        if not live:
            raise AppError("not_found", "This conversation is no longer in Gmail.", 404)
        if live[-1]["id"] != seen_message_id:
            raise AppError("conversation_changed", "A new message has arrived since this was checked. Check again before replying.", 409)
        existing = [_describe(gmail, store, d) for d in gmail.drafts_in(thread_id)]
        digest = content_hash(text)
        same = next((d for d in existing if d["hash"] == digest), None)
        if same and not replace:
            return {"draft_id": same["draft_id"], "message_id": same["message_id"], "thread_id": thread_id, "created": False, "note": "This reply is already saved as a draft."}
        if replace:
            target = next((d for d in existing if d["draft_id"] == replace["draft_id"]), None)
            if not target:
                raise AppError("draft_gone", "That draft is no longer in this conversation. It may have been sent or deleted.", 409)
            if target["message_id"] != replace["message_id"]:
                raise AppError("draft_changed", "That draft was edited in Gmail after you looked at it. It was not replaced.", 409, drafts=existing)
            if target["has_attachments"]:
                raise AppError("draft_has_files", "That draft has attachments, which would be lost. Edit it in Gmail.", 409)
        elif existing:
            raise AppError("draft_exists", "This conversation already has a draft. Choose whether to replace it.", 409, drafts=existing)
        to = recipients(thread, account, our_domains)
        raw = build_raw(thread, to, text, account, reply_all)
        try:
            d = gmail.update_draft(replace["draft_id"], raw, thread_id) if replace else gmail.create_draft(raw, thread_id)
        except AppError as e:
            if e.kind != "uncertain":
                raise
            # Look before reporting: it may have worked.
            d = next(({"id": x["draft_id"], "message": {"id": x["message_id"], "threadId": thread_id}} for x in (_describe(gmail, store, x) for x in gmail.drafts_in(thread_id)) if x["hash"] == digest), None)
            if d is None:
                raise
        message = d.get("message") or {}
        store.save_draft(d["id"], thread_id, str(message.get("id", "")), digest)
        outside = message.get("threadId") not in (None, thread_id)
        return {"draft_id": d["id"], "message_id": message.get("id", ""), "thread_id": thread_id, "created": not replace,
                "note": "Gmail saved this draft outside the conversation. Find it in Drafts." if outside else to["warning"]}
