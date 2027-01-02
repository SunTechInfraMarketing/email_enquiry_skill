"""The basic check: finds enquiries and facts with fixed rules. Needs no AI and sends nothing anywhere."""
from __future__ import annotations

import re

from ..checklist import ChecklistSet
from ..models import Claim, Conversation, Extraction
from . import facts as F
from . import text as T

INTENT = re.compile(r"\b(quot(e|es|ation|ations)|enquir(y|ies)|inquir(y|ies)|rf[qp]|tender|offer|rates?|propos(al|e)|require(d|ment|ments|s)?|looking for|needs?|needed|wants?|to hire|available for|intend|invite[ds]?|estimate|bid|bidding|interested in|following are the details|details (?:are|as) (?:below|under|follows)|on (hire|rent)|कोटेशन|रेट|चाहिए)\b|चाहिए|कोटेशन"
                    r"|\b(?:chahiye|karwana|banwana|banani hai|banana hai|bhej (?:do|dijiye|dena)|bhejna|bhejiye|bata (?:do|dijiye)|batao|kitna lagega)\b", re.I)
_OWN_WORK = re.compile(r"\b(?:our own|ourselves|by our own team|in-?house)\b", re.I)
_ASKS_TOO = re.compile(r"\b(?:also|quot\w+|rates?|offer|contractor|agency|enquiry|as well|bhi)\b", re.I)
# Mail that uses the same words but is not asking us to quote.
NOT_ENQUIRY = re.compile(
    r"\b(unsubscribe|curriculum vitae|my (resume|cv)|(attached|enclosed) (is )?my (resume|cv)|apply(ing)? for|job (application|opening|vacancy)|walk-?in"
    r"|newsletter|webinar|payment (received|reminder|advice)|(your|our) invoice|outstanding (dues|payment)|(tax|proforma) invoice"
    r"|we (are|r) (an? )?(leading |reputed |authori[sz]ed )?(manufacturers?|suppliers?|dealers?|exporters?|distributors?|stockists?)|we (supply|manufacture|deal in)|our (product range|catalogue|brochure)"
    r"|subscription|out of office|otp|password"
    r"|we can (?:offer|supply|give) (?:you )?(?:the )?(?:special|best|competitive|good|attractive) (?:rates?|prices?)|(?:rate|price) ?list (?:is )?(?:attached|enclosed)|share your (?:requirements?|enquir(?:y|ies))"
    r"|(?:operator|engineer|supervisor|driver|helper|foreman) (?:job|post|position)|(?:expected|current|my) salary|salary (?:rs\.? ?)?\d+"
    r"|stall (?:charges|booking|space)|early bird|delegate (?:fee|registration)|to exhibit|booking form)\b", re.I)


_NAME_LINE = re.compile(r"[A-Z][\w.&'()-]{0,40}(?:[\s,]+[A-Z][\w.&'()-]{0,40}){0,5}[\s,]*")


def _without_sender(sentences: list[str]) -> list[str]:
    """Leaves out the name and firm at the end: "Simhagirika Civil Works" does not ask for civil work."""
    end = len(sentences)
    while end > 1 and len(sentences) - end < 4 and _NAME_LINE.fullmatch(sentences[end - 1]):
        end -= 1
    return sentences[:end]


def classify(conv: Conversation, checklists: ChecklistSet) -> tuple[bool, list[str]]:
    """(is it an enquiry, which checklists). Built for the three standard lists; other lists need their own signals."""
    sources = [s for s in F.customer_sources(conv) if not s.document]
    lines = [T.squash(conv.subject)] if sources else []
    lines += [x for s in sources for x in _without_sender(s.sentences)]
    whole = "\n".join(lines)
    chosen = []
    by_id = {c.id: c for c in checklists.checklists}
    hire = by_id.get("hiring")
    machine = next((i.anchors for i in hire.items if i.id == "hiring.machinery_required"), None) if hire else None
    is_hire = lambda x: bool(hire and hire.signals and hire.signals.search(x))  # noqa: E731
    for c in checklists.checklists:
        if not c.signals:
            continue
        if c.id == "hiring":
            hit = any(is_hire(x) and (not machine or machine.search(x)) for x in lines) or (is_hire(whole) and machine and machine.search(whole) and "piling" not in chosen)
        elif c.id == "piling":
            # "piling rig on hire" is a hiring enquiry, not a piling job
            hit = any(c.signals.search(re.sub(r"\bpil(?:e|ing) (?:rigs?|machines?|equipment|hammers?)\b", " ", x, flags=re.I)) for x in lines if not (is_hire(x) and machine and machine.search(x)))
        else:
            # "RCC piles" is piling work. It says nothing about other civil work.
            hit = any(c.signals.search(re.sub(r"\bRCC\b(?=[^.;,\n]{0,40}\bpil(?:e|ing))", " ", x, flags=re.I)) for x in lines)
        if hit:
            chosen.append(c.id)
    if "hiring" in chosen and "piling" in chosen and any(_OWN_WORK.search(x) and re.search(r"\bpil", x, re.I) for x in lines):
        chosen.remove("piling")  # they do the piling themselves and only need the machine
    if "hiring" in chosen and machine and is_hire(lines[0]) and machine.search(lines[0]):
        # The subject asks for a machine. Words about the work it is for do not ask for that work too.
        chosen = [c for c in chosen if c == "hiring" or by_id[c].signals.search(re.sub(machine.pattern, " ", lines[0], flags=re.I)) or any(by_id[c].signals.search(x) and _ASKS_TOO.search(x) for x in lines[1:])]
    asked = bool(INTENT.search(whole)) and not NOT_ENQUIRY.search(whole)
    return asked and bool(chosen), chosen


def worth_sending(conv: Conversation, checklists: ChecklistSet) -> bool:
    """For automatic analysis: whether a message mentions our work at all. If not, nothing goes to the AI."""
    text = "\n".join([conv.subject, *(f"{m.text}\n{m.forwarded}" for m in conv.messages), *(d.filename for d in conv.documents)])
    return any(c.signals and c.signals.search(text) for c in checklists.checklists)


def _topic(conv: Conversation, labels: list[str]) -> str:
    s = re.sub(r"^\s*((re|fwd?|fw)\s*:\s*)+", "", conv.subject, flags=re.I)
    s = re.sub(r"^\s*(urgent\s*[:\-]?\s*)?(enquiry|inquiry|rf[qp]|request for (quotation|proposal)|quotation|quote|tender|requirement)s?\s*(required\s*)?(for|regarding|of|about|on|:|-|–)\s*", "", s, flags=re.I).strip(" .:-")
    return s if len(T.words(s)) >= 1 else " and ".join(x.lower() for x in labels)


def _contact(conv: Conversation) -> str:
    m = next((m for m in reversed(conv.messages) if not m.ours), None)
    if not m:
        return ""
    for line in m.signature.splitlines():
        line = line.strip(" ,.")
        if re.fullmatch(r"(?:(?:Mr|Ms|Mrs|Dr|Er)\.? )?[A-Z][a-z]+(?: [A-Z][a-z.]*){0,3}", line) and not re.search(r"regards|thanks|sincerely|faithfully|manager|engineer|director|limited|ltd", line, re.I):
            return line
    return m.from_name if re.fullmatch(r"[A-Z][a-z]+(?: [A-Z][a-z.]*){0,3}", m.from_name) else ""


def extract(conv: Conversation, checklists: ChecklistSet, choice: str = "") -> Extraction:
    is_enquiry, chosen = classify(conv, checklists)
    if choice:
        is_enquiry, chosen = True, [choice]
    x = Extraction(is_enquiry=is_enquiry, checklists=chosen if is_enquiry else [], contact_name=_contact(conv))
    labels = [checklists.get(c).label for c in x.checklists]
    x.topic = _topic(conv, labels)
    x.summary = f"{' and '.join(labels)} enquiry." if labels else "This does not look like an enquiry on any checklist."
    if not x.is_enquiry:
        return x
    sources = F.customer_sources(conv)
    for item in checklists.items(chosen):
        if item.internal:
            continue
        found, _ = F.resolve(F.scan(item, sources))
        if item.kind == "document":
            x.claims.append(Claim(item_id=item.id, claim="not_stated", confidence=0.9))
        elif found:
            # One value for each part, from the newest message that gives it.
            newest: dict[str, F.Fact] = {}
            rank = lambda f: (f.source.order, bool(T.numbers(f.value)) if not f.compare else False)  # noqa: E731 - "3 rigs" says more than "rigs"
            for f in found:
                if f.part not in newest or rank(f) > rank(newest[f.part]):
                    newest[f.part] = f
            value = ", ".join(f"{p.label} {newest[p.id].value}" if item.kind == "value" else newest[p.id].value for p in item.parts if p.id in newest) if item.parts else newest[""].value
            if item.kind == "scope" and item.parts:
                sides = {p.label: newest[p.id].value for p in item.parts if p.id in newest and newest[p.id].norm}
                value = next(iter(sides.values()), value) if len(set(sides.values())) <= 1 else "; ".join(f"{k}: {v}" for k, v in sides.items())
            x.claims.append(Claim(item_id=item.id, claim="stated", value=value, confidence=0.9, evidence=[f.evidence() for f in newest.values()]))
        else:
            seen = F.hint(item, sources)
            x.claims.append(Claim(item_id=item.id, claim="mentioned" if seen else "not_stated", confidence=0.7, evidence=[seen] if seen else []))
    return x
