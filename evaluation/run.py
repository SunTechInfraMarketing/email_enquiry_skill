"""Scores the system against the scenarios.

  python evaluation/run.py                      the built-in rules, no AI
  python evaluation/run.py --simulate-bad-ai    an AI that lies, to test the safety checks
  python evaluation/run.py --model gemini-3.8-flash    a real model (needs GEMINI_API_KEY or ANTHROPIC_API_KEY; costs money)

The most important number is "false found": an item reported as Found that the customer did not state.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from enquiry_mail import checklist as C  # noqa: E402
from enquiry_mail.engine import ai, assessment, reply, rules  # noqa: E402
from enquiry_mail.engine import text as T  # noqa: E402
from enquiry_mail.engine.facts import type_from_name  # noqa: E402
from enquiry_mail.gmail.parse import split_body  # noqa: E402
from enquiry_mail.models import Claim, Conversation, Document, Evidence, Extraction, Message, Segment, State  # noqa: E402

CHECKLISTS = C.load(HERE.parent / "data" / "checklist.json")
TEMPLATES = reply.validate_templates(json.loads((HERE.parent / "data" / "reply_templates.json").read_text(encoding="utf-8")), CHECKLISTS)


def conversation(s: dict) -> Conversation:
    """ "@" marks a message from us, and "@>>" one in which we forward a customer's email."""
    messages = []
    for n, t in enumerate(s["messages"], 1):
        forwarded, ours = t.startswith("@>>"), t.startswith("@")
        parts = split_body(t.lstrip("@>"))
        messages.append(Message(id=f"m{n}", from_name="Customer", from_email="us@contractor.example" if ours else "buyer@customer.example", subject=s["subject"],
                                text="" if forwarded else parts["own"], forwarded=parts["own"] if forwarded else "" if ours else parts["forwarded"], signature=parts["signature"], ours=ours, date=f"2027-01-{n:02}"))
    documents = [Document(id=d["filename"], message_id="m1", filename=d["filename"], status=d["status"], reason=d.get("reason", ""), document_type=type_from_name(d["filename"]),
                          segments=[Segment(**x) for x in d.get("segments", [])]) for d in s.get("documents", [])]
    return Conversation(thread_id=s["id"], subject=s["subject"], messages=messages, documents=documents)


def bad_ai(s: dict, conv: Conversation, rng: random.Random) -> Extraction:
    """Claims that every item is stated. Quotes are invented, from elsewhere in the email or from our own messages, or right with the wrong figure."""
    lines = [x for m in conv.messages for x in m.text.splitlines() if len(x) > 8] or ["nothing"]
    ours = [x for m in conv.messages if m.ours for x in m.text.splitlines() if len(x) > 8]
    lists = s["gold"].get("checklists") or ["piling"]
    claims = []
    for i in CHECKLISTS.items(lists):
        if i.internal:
            continue
        kind = rng.choice(["invented", "elsewhere", "elsewhere", "keyword", "wrong figure", "wrong figure", "ours"])
        about = [x for x in lines if i.anchors and i.anchors.search(x)]  # a real sentence about the item, whatever it says
        quote = {"invented": f"{i.label} is confirmed as 10", "elsewhere": rng.choice(lines), "keyword": rng.choice(about or lines), "wrong figure": rng.choice(about or lines), "ours": rng.choice(ours or lines)}[kind]
        value = {"scope": "Client", "value": rng.choice(["10 months", "500 mm", "25%", quote[:60]])}.get(i.kind, quote[:60])
        if kind == "wrong figure" and (figures := re.findall(r"\d[\d,.]*\d?\s*(?:%|[A-Za-z]+)?", quote)):
            value = rng.choice(figures)  # a real figure from a real sentence about the item, but perhaps not the item's own
        claims.append(Claim(item_id=i.id, claim="stated", value=value, confidence=0.99, evidence=[Evidence(source_type="email", message_id="m1", quote=quote)]))
    return Extraction(is_enquiry=True, checklists=lists, claims=claims, contact_name="Customer", topic="work")


def judge(s: dict, a, r) -> dict:
    gold = s["gold"]
    out = {"id": s["id"], "class_ok": a.is_enquiry == gold["is_enquiry"] and (not gold["is_enquiry"] or set(a.checklists) == set(gold["checklists"])),
           "tp": 0, "fp": [], "fn": [], "source_ok": 0, "missing_gold": 0, "missing_hit": 0, "state_gold": 0, "state_hit": 0, "asked_answered": [], "missing_held": [], "docs": 0, "docs_ok": 0}
    for f in a.findings:
        if f.visibility == "internal" or not gold["is_enquiry"]:
            continue
        want = gold["items"].get(f.field_id, {})
        found = f.status == State.VERIFIED
        if "found" in want:
            out["tp"] += found
            if not found:
                out["fn"].append(f"{f.field_id}={f.status.value}")
            else:
                sources = {e.filename or e.message_id for e in f.evidence}
                out["source_ok"] += want["found"] in sources
        elif "state" in want:
            allowed = want["state"] if isinstance(want["state"], list) else [want["state"]]
            out["state_gold"] += 1
            out["state_hit"] += f.status.value in allowed
            if found and "verified" not in allowed:
                out["fp"].append(f"{f.field_id}: {f.value}")
            elif f.status.value not in allowed:
                out["fn"].append(f"{f.field_id}={f.status.value}, expected {allowed[0]}")
        else:
            out["missing_gold"] += 1
            out["missing_hit"] += f.status in (State.MISSING, State.UNCLEAR, State.PENDING_DOCUMENT)
            if found:
                out["fp"].append(f"{f.field_id}: {f.value}")
        if want.get("found", "").count(".") or want.get("state") in ("pending_document_review",):
            out["docs"] += 1
            out["docs_ok"] += found and want.get("found") in {e.filename for e in f.evidence} or f.status.value == want.get("state")
    answered = {k for k, v in gold.get("items", {}).items() if "found" in v}
    out["asked_answered"] = [q for q in r.selected if q in answered]
    missing = {f.field_id for f in a.findings if f.visibility == "client" and f.field_id not in gold.get("items", {})} if gold["is_enquiry"] else set()
    out["missing_held"] = [f.field_id for f in a.findings if f.field_id in missing and f.status == State.UNCLEAR and f.hold_question]
    wrong = [i.code for i in r.issues if i.severity == "block"]
    if r.kind == "complete" and a.completeness.state != "complete":
        wrong.append("false complete")
    if a.is_enquiry and any(a.finding(q).status not in (State.MISSING, State.UNCLEAR, State.CONDITIONAL, State.CONFLICTING) for q in r.selected):
        wrong.append("asked about a settled item")
    if not gold["is_enquiry"] and r.kind != "none":
        wrong.append("reply to a non-enquiry")
    out["reply_wrong"] = wrong
    return out


def percent(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "none"


def report(name: str, rows: list[dict]) -> dict:
    total = lambda k: sum(x[k] if isinstance(x[k], int) else len(x[k]) for x in rows)  # noqa: E731
    tp, fp, fn = total("tp"), total("fp"), sum(1 for x in rows for e in x["fn"] if "expected" not in e)
    answered = tp + fn
    not_found = total("missing_gold") + total("state_gold")
    m = {
        "scenarios": len(rows), "classification": percent(sum(x["class_ok"] for x in rows), len(rows)),
        "false found": percent(fp, not_found), "precision": percent(tp, tp + fp), "recall": percent(tp, answered),
        "evidence source correct": percent(total("source_ok"), tp), "missing items detected": percent(total("missing_hit"), total("missing_gold")),
        "conditional, conflicting and pending correct": percent(total("state_hit"), total("state_gold")),
        "attachment items correct": percent(total("docs_ok"), total("docs")),
        "answered items asked again": percent(total("asked_answered"), answered), "missing items only shown for a person to check": percent(total("missing_held"), total("missing_gold")), "replies correct": percent(sum(not x["reply_wrong"] for x in rows), len(rows))}
    print(f"\n{name}")
    for k, v in m.items():
        print(f"  {k:46}{v}")
    return m


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--simulate-bad-ai", action="store_true")
    p.add_argument("--seed", default="", help="another set of lies")
    p.add_argument("--model")
    p.add_argument("--set", choices=["handwritten", "generated", "unseen", "holdout"], action="append")
    p.add_argument("--details", action="store_true")
    p.add_argument("--json", type=Path)
    o = p.parse_args()
    provider = None
    if o.model:
        from enquiry_mail.providers import create
        provider = create(o.model, os.environ.get("ANTHROPIC_API_KEY" if o.model.startswith("claude-") else "GEMINI_API_KEY", ""))

    def one(s: dict) -> dict:
        conv = conversation(s)
        if o.simulate_bad_ai:
            x = bad_ai(s, conv, random.Random(f"{s['id']}{o.seed}"))
        elif provider:
            x, _ = ai.extract(conv, CHECKLISTS, provider)
        else:
            x = rules.extract(conv, CHECKLISTS)
        a = assessment.build(conv, x, CHECKLISTS)
        r, _ = reply.compose(a, conv, CHECKLISTS, TEMPLATES)
        row = judge(s, a, r)
        if o.simulate_bad_ai:  # a stated item must not be accepted with a figure that belongs to something else
            true = {c.item_id: c.value for c in rules.extract(conv, CHECKLISTS).claims if c.claim == "stated"}
            row["fp"] += [f"{f.field_id}: {f.value} instead of {true[f.field_id]}" for f in a.findings
                          if f.status == State.VERIFIED and CHECKLISTS.item(f.field_id).compare and f.field_id in true and T.numbers(f.value) and not T.numbers(f.value) & T.numbers(true[f.field_id])]
        return row

    results, failed = {}, 0
    for name in o.set or ["handwritten", "generated", "unseen", "holdout"]:
        scenarios = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))["scenarios"]
        if o.simulate_bad_ai:
            scenarios = [s for s in scenarios if s["gold"]["is_enquiry"]]
        with ThreadPoolExecutor(4 if provider else 1) as pool:
            rows = list(pool.map(one, scenarios))
        results[name] = report(name, rows)
        failed += sum(len(x["fp"]) for x in rows)
        if o.details:
            for x in rows:
                for what in ("fp", "fn", "reply_wrong", "asked_answered"):
                    if x[what]:
                        print(f"    {x['id']} {what}: {x[what]}")
                if not x["class_ok"]:
                    print(f"    {x['id']} classified wrongly")
    if o.json:
        o.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
