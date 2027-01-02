"""Chooses how a reply is written: approved template, AI, a person, or no reply."""
from __future__ import annotations

from ..models import Assessment, State


def route(a: Assessment, ai_available: bool) -> tuple[str, list[str]]:
    """Returns (template | ai | manual | none, reasons). The order matters: safety first."""
    if not a.is_enquiry:
        return "none", ["This is not an enquiry on any checklist."]
    client = [f for f in a.findings if f.visibility == "client"]
    manual = []
    if a.processing == "incomplete":
        manual.append("The check is incomplete.")
    if any(f.status == State.CONFLICTING for f in client):
        manual.append("Two sources disagree.")
    shaky = [f for f in client if f.status == State.UNCLEAR and f.evidence and not f.hold_question]
    if len(shaky) > max(3, len(client) // 4):
        manual.append("Too many findings could not be confirmed.")
    if manual:
        return "manual", manual
    complex_ = []
    if len(a.checklists) > 1:
        complex_.append("More than one kind of work is asked for.")
    if sum(f.status == State.CONDITIONAL for f in client) >= 2:
        complex_.append("Several requirements are conditional.")
    if a.language not in ("en", ""):
        complex_.append("The customer does not write in English.")
    if complex_:
        if ai_available:
            return "ai", complex_
        return "template", [*complex_, "AI replies are not set up, so the standard template is used."]
    return "template", ["A routine enquiry."]
