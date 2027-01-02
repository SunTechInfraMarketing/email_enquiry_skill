"""Decides the status of each checklist item from a proposed claim and the original text.

The AI proposes, this module decides. It can lower a claim but never accept one without checking it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..checklist import Item
from ..models import Claim, Conversation, Document, Evidence, Finding, State
from . import facts as F
from . import text as T

MIN_CONFIDENCE = 0.6


@dataclass
class Located:
    source: F.Source
    sentence: str
    evidence: Evidence


class Checker:
    def __init__(self, conv: Conversation, signals: dict[str, re.Pattern] | None = None, items: list[Item] = ()):
        self.conv = conv
        self.items = [i for i in items if i.kind == "value" and i.compare or i.parts]
        self.signals = signals or {}  # what tells the chosen checklists apart, when there is more than one
        self.sources = F.customer_sources(conv)
        self.unread = [d for d in conv.documents if d.status in F.UNREAD]
        self._ours = [T.plain(m.text) for m in conv.messages if m.ours]
        self._signatures = [T.plain(m.signature) for m in conv.messages if m.signature]

    # ---- quotes ----------------------------------------------------------------------------------------------

    def locate(self, e: Evidence) -> list[Located] | str:
        """Finds a quote in the customer's text, sentence by sentence. Returns a reason when it cannot be used."""
        quote = T.plain(e.quote).strip(" .…\"'")
        if len(quote) < 3 or not re.search(r"\w{2,}|\d", quote):
            return "The quote is too short to check."
        pattern = re.compile((r"(?<!\w)" if quote[0].isalnum() else "") + re.escape(quote) + (r"(?!\w)" if quote[-1].isalnum() else ""))
        hits = [s for s in self.sources if pattern.search(s.flat)]
        if e.source_type == "attachment":
            hits = [s for s in hits if s.document and (s.document.id == e.attachment_id or (e.filename and s.document.filename == e.filename))]
        else:
            hits = [s for s in hits if not s.document]
        if not hits:
            if any(pattern.search(t) for t in self._ours):
                return "The quote is from our own message, not the customer's."
            if any(pattern.search(t) for t in self._signatures):
                return "The quote is from an email signature."
            return "The quoted words are not in the source named."
        same_place = [s for s in hits if (s.evidence.message_id == e.message_id if e.source_type == "email" else (s.evidence.page, s.evidence.sheet) == (e.page, e.sheet))]
        source = (same_place or hits)[0]
        whole = [x for x in source.sentences if pattern.search(T.plain(x))]
        if whole:
            return [Located(source, whole[0], source.evidence.model_copy(update={"quote": re.sub(r"\s+", " ", e.quote).strip()[:400]}))]
        # The quote runs over several sentences. Each is judged alone, so one cannot borrow words from another.
        inside = [x for x in source.sentences if len(x) > 3 and T.plain(source.original.get(x, x)).strip(" .") in quote]
        if not inside:
            return "The quote cuts across sentences, so it cannot be checked."
        return [Located(source, x, source.cite(x)) for x in inside]

    # ---- documents that could hold the answer ------------------------------------------------------------------

    def unread_for(self, item: Item) -> list[Document]:
        if not item.may_be_in and not item.document_type:
            return []
        wanted = set(item.may_be_in) | {item.document_type}
        return [d for d in self.unread if d.document_type == "other" or d.document_type in wanted]

    def already_asked(self, item: Item) -> bool:
        return bool(item.anchors) and any(item.anchors.search(x) for m in self.conv.messages if m.ours for x in T.sentences(m.text))

    # ---- the decision --------------------------------------------------------------------------------------------

    def check(self, item: Item, claim: Claim | None) -> Finding:
        f = Finding(field_id=item.id, label=item.label, checklist=item.checklist, category=item.category, visibility=item.visibility,
                    required=item.required, question=item.question, status=State.NOT_CHECKED, already_asked=not item.internal and self.already_asked(item))
        if item.internal:
            self._internal(item, f)
            return f
        if claim is None:
            return self._set(f, State.UNPROCESSED, "The check did not return a result for this item. Look yourself or check again.")
        f.confidence = claim.confidence
        self._judge(item, claim, f)
        if f.status == State.MISSING and self.conv.unread_messages and not f.evidence:
            # Asking for something the customer already wrote would look careless, so this is not ticked by default.
            f.note, f.hold_question = "Not found in the messages that could be read. Some messages were not opened.", True
        return f

    def _judge(self, item: Item, claim: Claim, f: Finding) -> None:
        if item.kind == "document":
            self._document(item, claim, f)
            return
        found, conflicts = F.resolve(F.scan(item, self.sources))
        if claim.claim in ("stated", "conditional", "conflicting"):
            self._stated(item, claim, f, found)
        elif claim.claim == "not_applicable":
            self._not_applicable(item, claim, f)
        else:
            self._absent(item, claim, f, found)
        if conflicts:
            self._conflict(item, f, conflicts)

    @staticmethod
    def _set(f: Finding, state: State, note: str = "", **more) -> Finding:
        f.status, f.note = state, note
        for k, v in more.items():
            setattr(f, k, v)
        return f

    def _internal(self, item: Item, f: Finding) -> None:
        f.question = ""
        f.note = "For our team to find out."
        if item.anchors:
            for s in self.sources:
                hit = next((x for x in s.sentences if item.anchors.search(x)), None)
                if hit:
                    f.note = "For our team to find out. The customer mentions it."
                    f.evidence = [s.cite(hit)]
                    return

    def _stated(self, item: Item, claim: Claim, f: Finding, found: list[F.Fact]) -> None:
        f.value, f.unit = claim.value.strip()[:300], claim.unit.strip()[:40]
        full_value = f"{f.value} {f.unit}".strip()
        scans = {d.id for d in self.conv.documents if d.status in ("unreadable", "partial") and d.binary_b64}
        if claim.evidence and all(e.attachment_id in scans for e in claim.evidence) and any(isinstance(self.locate(e), str) for e in claim.evidence):
            self._set(f, State.PENDING_DOCUMENT, "The AI read this from a scan or picture, so it cannot be checked automatically. Open the file to confirm.", evidence=claim.evidence)
            return
        located, problems = [], []
        for e in claim.evidence:
            r = self.locate(e)
            if isinstance(r, str):
                problems.append(r)
            else:
                located += r
        if not located:
            # The built-in rules may have found the same value with evidence of their own.
            agree = [x for x in found if self._agrees(item, full_value, x)]
            if not agree:
                self._set(f, State.UNCLEAR, problems[0] if problems else "No supporting quote was given.")
                return
            located = [Located(x.source, x.sentence, x.evidence()) for x in agree]
        f.evidence = [x.evidence for x in located]
        usable, reason = [], ""
        # Diameter and depth may be stated in two sentences, so their figures are looked for in all the quotes together.
        figures = set().union(*(T.numbers(x.sentence, grades=False) for x in located)) if item.parts else None
        for x in located:
            problem = self._problem(item, full_value, x, figures)
            if problem:
                reason = reason or problem
            else:
                usable.append(x)
        if not usable:
            waiting = reason in (LATER, ASKING)
            self._set(f, State.MISSING if waiting else State.UNCLEAR, reason, **({"value": "", "unit": ""} if waiting else {}))
            # The quote is real, and only its meaning is in doubt: a person looks before the customer is asked.
            f.hold_question = reason in (UNSURE, UNRELATED) and claim.confidence >= MIN_CONFIDENCE
            return
        f.evidence = [x.evidence for x in usable]
        lacking = self._lacking_parts(item, usable, found)
        if lacking:
            names = " and ".join(p.label for p in lacking)
            self._set(f, State.UNCLEAR, f"Only part of this is stated. Not found: {names}.")
            if item.kind == "value":
                f.question = f"Please confirm the {'pile ' if item.checklist == 'piling' else ''}{names}."
            return
        outdated = self._outdated(item, full_value, usable, found)
        if outdated:
            self._set(f, State.CONFLICTING, f"A later message gives a different value: {outdated.value}.", evidence=[*f.evidence, outdated.evidence()])
            f.question = self._which(item, f.value, outdated.value)
            return
        if claim.claim == "conflicting":
            self._set(f, State.CONFLICTING, claim.reason[:200] or "The sources may disagree.")
            f.question = f"Please confirm the correct {_noun(item)}, as we found different details in your messages."
            return
        if claim.confidence < MIN_CONFIDENCE:
            self._set(f, State.UNCLEAR, "The AI was not confident about this.")
            return
        if claim.claim == "conditional" or any(T.hedged(x.sentence, item.kind) for x in usable):
            self._set(f, State.CONDITIONAL, "Stated, but approximate or subject to change.", verified_by="code")
            f.question = f"Please confirm whether the {_noun(item)} is final. Your message says: \"{_short(usable[0].sentence)}\""
            return
        self._set(f, State.VERIFIED, "", verified_by="code")

    def _problem(self, item: Item, value: str, x: Located, figures: set[float] | None = None) -> str:
        """Why a real quote still does not prove the value. Empty when it does."""
        s = x.sentence
        quote, plain = T.plain(x.evidence.quote), T.plain(s)
        at = plain.find(quote)
        clause = T.clause_around(plain, max(at, 0), max(at, 0) + len(quote))
        if item.anchors and not item.anchors.search(s):
            return UNRELATED
        if F.off_topic(item, x.source, s):
            return "The quote is about something else."
        specs = item.parts or (item,)
        if item.kind != "scope" and not any(F._value_in(s, p, p.anchors) for p in specs) and any(p.exclude and p.exclude.search(clause) for p in specs):
            return "The quote is about something else."
        hit = item.value and F._value_in(s, item, item.anchors)
        if T.deferred(s) and not ((item.negative_is_answer and hit) or (item.kind == "scope" and self._sides(item, s))):
            return LATER
        if T.is_question(s, has_value=bool(T.numbers(s)) and item.kind == "value"):
            return ASKING
        if item.kind == "scope":
            sides = self._sides(item, s)
            each = [F.scope_sides(s, p.anchors, item.checklist == "hiring", item.exclude) for p in item.parts if not p.mention]
            if len(sides) > 1 and each and all(len(x) <= 1 for x in each):
                return ""  # for example, electricity from one side and water from the other
            if len(sides) > 1:
                return "The quote mentions both sides, so it is not clear who provides this."
            if not sides:
                return "The quote does not say who provides this."
            claimed = _claimed_side(value)
            if claimed and claimed not in sides:
                return "The quote says the opposite of the value given."
            return ""
        if not value:
            return "No value was given."
        wanted = T.numbers(value)
        if not T.fits(specs[0].compare, value):
            return "The value is not the kind of answer this item needs."
        if item.compare and hit:
            measured = T.measure(item.compare, value)
            if measured is None or hit[1] is None:  # cannot be compared as an amount, so the words must be the same
                a, b = T.plain(value), T.plain(hit[0])
                return "" if a in b or b in a else "The value does not match the quote."
            return "" if T.same(item.compare, measured, hit[1]) else "The value does not match the quote."
        if wanted and not wanted <= (figures or T.numbers(s, grades=item.compare == "" and not item.parts)):
            return "The value contains a number that is not in the quote."
        if item.compare and not hit and T.measure(item.compare, value) is None:
            return UNSURE
        if item.compare and not hit and self._belongs_elsewhere(item, s, wanted):
            return "The quote gives this figure for something else."
        if item.value and not hit and not (item.compare and wanted):
            return UNSURE
        if hit and wanted and T.numbers(hit[0]) and not wanted & T.numbers(hit[0]):
            return "The value does not match the quote."
        if item.kind in ("value",) and item.compare not in ("", "date", "choice") and not wanted and not T.NEGATED.search(value):
            return "No figure was given."
        if not item.compare and not item.parts and not T.covered(value, s):
            return "The value says more than the quote does."
        if not wanted and not (T.words(value) & T.words(s)):
            return "The value does not match the words quoted."
        if T.NEGATED.search(value) and not T.NEGATED.search(s):
            return "The value is negative, but the quote is not."
        if T.NEGATED.search(s) and not T.NEGATED.search(value) and not item.negative_is_answer and not wanted:
            return "The quote is negative, but the value is not."
        return ""

    def _belongs_elsewhere(self, item: Item, sentence: str, wanted: set[float]) -> bool:
        """ "11 m long below cut-off level" gives the length, not the cut-off level, although it names both."""
        for o in self.items:
            if o.id != item.id and o.shared != item.shared:
                for p in o.parts or (o,):
                    if p.compare and (hit := F._value_in(sentence, p, p.anchors)) and wanted & T.numbers(hit[0]):
                        return True
        return False

    def _sides(self, item: Item, sentence: str) -> set[str]:
        return F.scope_sides(sentence, item.anchors, item.checklist == "hiring", item.exclude) if item.anchors else set()

    @staticmethod
    def _agrees(item: Item, value: str, fact: F.Fact) -> bool:
        if item.kind == "scope":
            return _claimed_side(value) == fact.norm
        if item.parts:
            return bool(T.numbers(value)) and T.numbers(fact.value) <= T.numbers(value)
        if item.compare:
            measured = T.measure(item.compare, value)
            return measured is not None and T.same(item.compare, measured, fact.norm)
        return T.squash(value) in T.squash(fact.sentence) and len(value) > 3

    def _lacking_parts(self, item: Item, usable: list[Located], found: list[F.Fact]) -> list:
        have = {x.part for x in found}
        out = []
        for p in item.parts:
            if p.id in have:
                continue
            if item.kind == "scope":
                if not p.mention and any(F.scope_sides(x.sentence, p.anchors, item.checklist == "hiring", item.exclude) for x in usable):
                    continue
                if p.mention and any(p.anchors.search(x.sentence) for x in usable):
                    continue
            elif any(p.anchors.search(x.sentence) and not (p.exclude and p.exclude.search(x.sentence)) and T.numbers(x.sentence) for x in usable) and not p.value:
                continue
            out.append(p)
        return out

    @staticmethod
    def _outdated(item: Item, value: str, usable: list[Located], found: list[F.Fact]) -> F.Fact | None:
        """A later message that gives a different value from the one claimed."""
        last = max(x.source.order for x in usable)
        later = [x for x in found if x.source.order > last and x.norm is not None]
        if not later:
            return None
        if item.parts and item.kind == "value":
            return next((x for x in later if not T.numbers(x.value) <= T.numbers(value)), None)
        claimed = _claimed_side(value) if item.kind == "scope" else T.measure(item.compare, value) if item.compare else None
        return next((x for x in later if claimed is not None and not T.same(x.compare, claimed, x.norm)), None)

    @staticmethod
    def _which(item: Item, a: str, b: str) -> str:
        return f"Please confirm the correct {_noun(item)}. Your messages mention both \"{_short(a)}\" and \"{_short(b)}\"."

    def _conflict(self, item: Item, f: Finding, conflicts: list[F.Conflict]) -> None:
        c = conflicts[0]
        self._set(f, State.CONFLICTING, f"Two sources disagree: \"{_short(c.first.value)}\" and \"{_short(c.second.value)}\".",
                  evidence=[c.first.evidence(), c.second.evidence()], verified_by="code", value="", unit="", hold_question=False)
        f.question = self._which(item, c.first.value, c.second.value)

    def _not_applicable(self, item: Item, claim: Claim, f: Finding) -> None:
        located = [x for e in claim.evidence if not isinstance(r := self.locate(e), str) for x in r]
        if not located:
            self._set(f, State.UNCLEAR, "The AI says this does not apply, but gave no evidence that could be checked.")
            return
        # Not "verified": whether an item applies is a judgement, so a person confirms it.
        self._set(f, State.NOT_APPLICABLE, f"Suggested by the AI: {claim.reason[:200] or 'does not apply to this job'}. Please confirm.",
                  evidence=[x.evidence for x in located], hold_question=True)

    def _absent(self, item: Item, claim: Claim, f: Finding, found: list[F.Fact]) -> None:
        have = {x.part for x in found}
        if found and all(p.id in have for p in item.parts):
            self._set(f, State.UNCLEAR, "Reported as missing, but this sentence may answer it. Please check.",
                      value=found[0].value, evidence=[found[0].evidence()], hold_question=True)
            return
        files = self.unread_for(item) or (self.unread if claim.claim == "in_unread_attachment" else [])
        if files:
            self._set(f, State.PENDING_DOCUMENT, f"May be in a file that was not fully read: {_names(files)}.",
                      evidence=[Evidence(source_type="attachment", message_id=d.message_id, attachment_id=d.id, filename=d.filename) for d in files[:3]])
            return
        note = ""
        if claim.claim == "mentioned":
            located = [x for e in claim.evidence if not isinstance(r := self.locate(e), str) for x in r]
            if located:
                self._set(f, State.UNCLEAR, "This sentence may answer it. Please check.", evidence=[x.evidence for x in located], hold_question=True)
                return
        if item.kind == "scope" and item.anchors:
            for s in self.sources:
                hit = next((x for x in s.sentences if item.anchors.search(x) and F.names_a_side(x) and not self._sides(item, x) and not T.is_question(x) and not T.deferred(x)
                            and not (item.exclude and item.exclude.search(x))), None)
                if hit:
                    self._set(f, State.UNCLEAR, "The email mentions this, but not clearly who provides it.", evidence=[s.cite(hit)])
                    return
        if item.anchors:
            for s in self.sources:
                hit = next((x for x in s.sentences if item.anchors.search(x) and T.deferred(x)), None)
                if hit:
                    note = LATER
                    f.evidence = [s.cite(hit)]
                    break
        self._set(f, State.MISSING, note)

    def _document(self, item: Item, claim: Claim, f: Finding) -> Finding:
        """Documents are judged on their content. Neither the AI's word nor a file name is enough."""
        best = None
        for d in self.conv.documents:
            about = {c for c, p in self.signals.items() if p.search("\n".join([d.filename, *(s.text for s in d.segments)]))}
            if about and item.checklist not in about:
                continue  # two kinds of work are asked for, and this file is about the other one
            score, place = F.document_matches(item, d)
            if score >= item.min_markers and place and (best is None or score > best[0]):
                best = (score, place, d)
        if best:
            _, place, d = best
            ev = place.evidence.model_copy(update={"quote": F.marker_quote(item, place)})
            if d.status == "partial":
                return self._set(f, State.CONDITIONAL, f"{d.filename} looks right, but only part of it could be read. {d.reason}".strip(), value=d.filename, evidence=[ev], hold_question=True)
            return self._set(f, State.VERIFIED, "The content looks like this document. Its completeness was not judged.", value=d.filename, evidence=[ev], verified_by="code", confidence=1.0)
        files = self.unread_for(item)
        if files:
            return self._set(f, State.PENDING_DOCUMENT, f"Open to check: {_names(files)}.",
                             evidence=[Evidence(source_type="attachment", message_id=d.message_id, attachment_id=d.id, filename=d.filename) for d in files[:3]])
        for s in self.sources:
            if not s.document and item.markers and sum(bool(m.search(s.text)) for m in item.markers) >= item.min_markers:
                return self._set(f, State.CONDITIONAL, "The email itself seems to contain this. Please check that it is complete.",
                                 evidence=[s.evidence.model_copy(update={"quote": F.marker_quote(item, s)})], hold_question=True)
        named = [d for d in self.conv.documents if d.document_type == item.document_type and d.status in F.READABLE]
        if named:
            return self._set(f, State.UNCLEAR, f"{_names(named)} is named like this document, but its content does not look like one.",
                             evidence=[Evidence(source_type="attachment", message_id=d.message_id, attachment_id=d.id, filename=d.filename) for d in named[:3]])
        said = F.mentions_attached(item, self.sources)
        if said:
            f.question = f"Your email mentions the {_noun(item)}, but we could not find it among the attachments. Could you please send it again?"
            return self._set(f, State.MISSING, "The email says it is attached, but no such file was found.", evidence=[said.evidence])
        for s in self.sources:
            hit = next((x for x in s.sentences if not s.document and item.anchors and item.anchors.search(x) and T.deferred(x)), None)
            if hit:
                return self._set(f, State.MISSING, LATER, evidence=[s.cite(hit)])
        if claim.claim in ("stated", "conditional"):
            return self._set(f, State.MISSING, "Reported as received, but no such document is in the thread.")
        return self._set(f, State.MISSING)


LATER = "The customer says this is not available yet or will follow."
UNRELATED = "The quote does not seem to mention this item. Please check."
UNSURE = "This item is mentioned, but the answer could not be confirmed automatically. Please check."
ASKING = "The customer is asking about this, not telling us."


def _claimed_side(value: str) -> str | None:
    """Reads a value written from our side: "client" is the customer, "our" and "us" are our company."""
    t = T.squash(value)
    client = bool(re.search(r"\b(client|customer|hirer|free issue|free of cost|their)\b", t))
    us = bool(re.search(r"\b(our|us|we|contractor|vendor|bidder|agency)\b", t))
    return "client" if client and not us else "us" if us and not client else None


def _noun(item: Item) -> str:
    base = item.scope_name or item.label.split(":")[0].split("(")[0]
    base = re.sub(r"^Has the client been awarded.*", "award status", base).strip().rstrip("?")
    return base if base.isupper() or base[:2].isupper() else base[:1].lower() + base[1:]


def _short(s: str, n: int = 110) -> str:
    s = re.sub(r"\s+", " ", s).strip().replace('"', "'")
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def _names(docs: list[Document]) -> str:
    names = list(dict.fromkeys(d.filename for d in docs))
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
