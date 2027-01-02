"""Turns checked findings into an assessment, and decides whether the enquiry is complete."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from ..checklist import ChecklistSet
from ..models import SETTLED, STATE_LABELS, Assessment, Claim, Completeness, Conversation, Evidence, Extraction, Finding, State
from . import text as T
from .evidence import Checker

PUBLIC_DOMAINS = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "outlook.com", "hotmail.com", "live.com", "rediffmail.com", "icloud.com", "aol.com", "proton.me", "protonmail.com", "zoho.com", "ymail.com", "msn.com"}
ASK = {State.MISSING, State.UNCLEAR, State.CONDITIONAL, State.CONFLICTING}


def validate_extraction(x: Extraction, checklists: ChecklistSet, wanted: list[str]) -> tuple[dict[str, Claim], list[str]]:
    """Rejects unknown and repeated IDs. Items the extractor left out are reported, never filled in."""
    problems, claims = list(x.problems), {}
    allowed = {i.id for i in checklists.items(wanted)}
    known = {i.id for i in checklists.items()}
    repeated = set()
    for c in x.claims:
        if c.item_id not in known:
            problems.append("The check returned an item that is not on any checklist. It was ignored.")
        elif c.item_id not in allowed:
            continue  # an item from a checklist that was not chosen
        elif c.item_id in claims:
            repeated.add(c.item_id)
        else:
            claims[c.item_id] = c
    for item_id in repeated:  # two answers for one item: neither can be trusted
        del claims[item_id]
        problems.append(f"The check gave two answers for '{checklists.item(item_id).label}'. Both were ignored.")
    left_out = [i for i in checklists.items(wanted) if not i.internal and i.id not in claims]
    if left_out:
        problems.append(f"{len(left_out)} checklist item{'s were' if len(left_out) > 1 else ' was'} not processed.")
    return claims, list(dict.fromkeys(problems))


def completeness(findings: list[Finding], processing_ok: bool, gaps: list[str], unread: int) -> Completeness:
    """Depends on the findings alone. There is deliberately no argument for the questions a person ticked."""
    mandatory = [f for f in findings if f.required and f.visibility == "client"]
    open_ = [f for f in mandatory if f.status not in SETTLED or (f.status == State.NOT_APPLICABLE and f.verified_by != "person")]
    reasons = []
    if not processing_ok:
        reasons.append("Some items were not processed.")
    reasons += gaps
    if unread:
        reasons.append(f"{unread} attachment{'s have' if unread > 1 else ' has'} not been fully read.")
    missing = [f.field_id for f in open_ if f.status == State.MISSING]
    if open_ and any(f.status != State.UNPROCESSED for f in open_):
        state = "incomplete"
    elif reasons or open_ or not mandatory:
        state = "undetermined"
    else:
        state = "complete"
    return Completeness(state=state, mandatory_missing=missing, outstanding=[f.field_id for f in open_], reasons=reasons)


def refresh(a: Assessment, unread: int) -> Assessment:
    """Recalculates everything that follows from the findings."""
    for f in a.findings:
        f.status_label = "To find out" if f.visibility == "internal" and f.status == State.NOT_CHECKED else STATE_LABELS[f.status]
    a.completeness = completeness(a.findings, a.processing == "complete", a.gaps, unread)
    a.readiness = {}
    for f in a.findings:
        r = a.readiness.setdefault(f.category if f.visibility == "client" else "internal", {"found": 0, "total": 0})
        r["total"] += 1
        r["found"] += f.status in SETTLED and f.verified_by != "none"
    seen: set[str] = set()
    a.suggested_questions = []
    for f in a.findings:
        if f.visibility == "client" and f.status in ASK and not f.hold_question and f.question not in seen:
            seen.add(f.question)
            a.suggested_questions.append(f.field_id)
    a.internal_tasks = [f.field_id for f in a.findings if f.visibility == "internal" and f.status == State.NOT_CHECKED]
    return a


def _safe_name(name: str, conv: Conversation) -> str:
    """The greeting name must be a plain name that really appears in the customer's details."""
    name = re.sub(r"\s+", " ", name or "").strip(" ,.")
    if not name or len(name) > 50 or not re.fullmatch(r"[^\W\d_]+(?:[ .'-]+[^\W\d_]+){0,4}\.?", name):
        return ""
    theirs = T.squash(" ".join(f"{m.from_name} {m.signature} {m.forwarded} {m.text[-400:]}" for m in conv.messages if not m.ours or m.forwarded))
    core = [w for w in re.findall(r"[^\W\d_]+", T.squash(name)) if w not in {"mr", "ms", "mrs", "dr", "sir", "madam", "shri", "smt"}]
    return name if core and all(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", theirs) for w in core) else ""


_TOPIC_BAD = re.compile(r"https?:|www\.|@|\d{6,}|[₹$€]|\brs\b|\b(pay|bank|account|available|availability|confirm|accept|price|guarantee)\b|[\n.!?;]", re.I)


def _safe_topic(topic: str, conv: Conversation) -> str:
    topic = re.sub(r"\s+", " ", topic or "").strip(" .,")
    if not topic or len(topic) > 120 or _TOPIC_BAD.search(topic):
        return ""
    theirs = T.words(" ".join([conv.subject, *(f"{m.text} {m.forwarded}" for m in conv.messages if not m.ours or m.forwarded)]))
    mine = T.words(topic)
    return topic if mine and len(mine & theirs) >= max(1, len(mine) * 0.5) else ""


def _company(conv: Conversation) -> str:
    first = next((m for m in conv.messages if not m.ours), None)
    if not first or "@" not in first.from_email:
        return ""
    domain = first.from_email.rsplit("@", 1)[1].lower()
    return "" if domain in PUBLIC_DOMAINS else domain


_PROJECT = re.compile(r"^\W{0,3}(?:name of (?:the )?(?:work|project)|project(?: name| title)?)[^\S\n]{0,3}[:\-\u2013][^\S\n]{0,3}(\S.{2,150}?)\W*$", re.I | re.M)


def _project(conv: Conversation) -> str:
    texts = [f"{m.text}\n{m.forwarded}" for m in reversed(conv.messages) if not m.ours or m.forwarded]
    return next((m[1] for t in texts if (m := _PROJECT.search(t))), "")


def build(conv: Conversation, x: Extraction, checklists: ChecklistSet, engine: dict | None = None, choice: str = "") -> Assessment:
    wanted = [choice] if choice else [c for c in dict.fromkeys(x.checklists) if c in {k.id for k in checklists.checklists}]
    problems: list[str] = []
    is_enquiry = bool(choice) or x.is_enquiry
    if not choice and len(wanted) != len(set(x.checklists)):
        problems.append("The check named a checklist that does not exist. It was ignored.")
    if is_enquiry and not wanted:
        problems.append("No checklist could be matched to this enquiry.")
    first = next((m for m in conv.messages if not m.ours), conv.messages[0] if conv.messages else None)
    a = Assessment(
        id=uuid.uuid4().hex, thread_id=conv.thread_id, account=conv.account, checklist_version=checklists.version,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), is_enquiry=is_enquiry, subject=conv.subject,
        sender=f"{first.from_name} <{first.from_email}>".strip() if first else "", company=_company(conv), project_name=_project(conv), summary=x.summary.strip()[:600],
        contact_name=_safe_name(x.contact_name, conv), topic=_safe_topic(x.topic, conv), language=(x.language or "en").lower()[:5],
        completeness=Completeness(state="undetermined"), gaps=list(conv.gaps), engine=engine or {}, source=conv.source,
        documents=[d.model_dump(exclude={"segments", "binary_b64"}) for d in conv.documents])
    if not is_enquiry:
        a.problems = problems
        return a
    claims, more = validate_extraction(x, checklists, wanted)
    a.problems = list(dict.fromkeys(problems + more))
    a.processing = "incomplete" if a.problems else "complete"
    a.checklists, a.checklist_labels = wanted, [checklists.get(c).label for c in wanted]
    signals = {c: checklists.get(c).signals for c in wanted}
    checker = Checker(conv, signals if len(wanted) > 1 and all(signals.values()) else None, checklists.items(wanted))
    a.findings = [checker.check(i, claims.get(i.id)) for i in checklists.items(wanted)]
    text = "\n".join(s.text for s in checker.sources if not s.document)
    for c in checklists.checklists:
        if c.id not in wanted and not choice and c.signals and c.signals.search(text):
            a.notices.append(f"This may also involve {c.label.lower()}. Choose that checklist to check it.")
    return refresh(a, len(checker.unread))


def review(a: Assessment, field_id: str, decision: str, value: str = "") -> Assessment:
    """Records a person's own decision about one item."""
    f = a.finding(field_id)
    if f is None:
        raise KeyError(field_id)
    states = {"found": State.VERIFIED, "not_applicable": State.NOT_APPLICABLE, "missing": State.MISSING}
    f.status, f.verified_by, f.note, f.hold_question = states[decision], "person", "Set by you.", False
    if decision == "found":
        f.value = value.strip()[:300] or f.value
        f.evidence = [*f.evidence, Evidence(source_type="person", quote="")]
    unread = sum(d["status"] in ("partial", "unreadable", "unsupported", "link") for d in a.documents)
    return refresh(a, unread)
