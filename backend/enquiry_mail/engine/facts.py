"""Finds checklist facts in a conversation with fixed rules.

Used in three ways: to cross-check the AI, to notice contradictions, and as the basic check when no AI is set up.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..checklist import Item, Part
from ..models import Conversation, Document, Evidence
from . import text as T

READABLE = {"read", "partial"}
UNREAD = {"partial", "unreadable", "unsupported", "link"}


@dataclass
class Source:
    """One piece of customer text: a message, a forwarded email, or part of a document."""
    order: int
    text: str
    evidence: Evidence
    document: Document | None = None
    sentences: list[str] = field(default_factory=list)

    soil: bool = False
    asked: dict[str, str] = field(default_factory=dict)  # our numbered questions, when this message answers them by number
    header: list[str] = field(default_factory=list)  # the column names of the table this text belongs to

    def __post_init__(self):
        # With and without the list numbers, because a quote may leave them out.
        self.flat = T.plain(self.text) + "\n" + T.plain("\n".join(T.LIST_ITEM.sub("", x.strip()) for x in self.text.splitlines()))
        # Sentence as it is judged -> the customer's own words, where words had to be added to understand it.
        self.original: dict[str, str] = {}
        text = self._with_questions() if self.asked else self._with_columns() if self.document else self.text
        self.sentences = T.sentences(text)

    def _with_questions(self) -> str:
        """ "1. 600 mm" becomes "Pile dia: 600 mm" when our question 1 was about the pile diameter."""
        out = []
        for line in self.text.splitlines():
            m = _NUMBERED.match(line)
            if m and (about := self.asked.get(m[1])):
                new = f"{about}: {m[2].strip()}"
                for x in T.sentences(new):
                    self.original[x] = m[2].strip()
                line = new
            out.append(line)
        return "\n".join(out)

    def _with_columns(self) -> str:
        """ "Steel | - | Yes" becomes "Steel | Contractor" when the column names are the two parties."""
        out, header = [], self.header
        for line in self.text.splitlines():
            cells = [c.strip() for c in line.split("|")]
            if len(cells) >= 3:
                if parties := _party_columns(cells):
                    header = parties
                elif header:
                    marked = [header[n] for n, c in enumerate(cells[:len(header)]) if _party_name(header[n]) and _TICK.fullmatch(c)]
                    about = " ".join(c for n, c in enumerate(cells) if n < len(header) and not _party_name(header[n]))
                    if len(marked) == 1:
                        new = f"{about} | {re.sub(r'^sub[- ]?', '', marked[0], flags=re.I)}"
                        for x in T.sentences(new):
                            self.original[x] = re.sub(r"\s+", " ", line).strip()
                        line = new
            out.append(line)
        return "\n".join(out)

    def cite(self, sentence: str) -> Evidence:
        """The customer's own words, without anything that was added to understand them."""
        return self.evidence.model_copy(update={"quote": self.original.get(sentence, sentence)[:400]})

    @property
    def key(self) -> str:
        return self.evidence.attachment_id or self.evidence.message_id or ""


@dataclass
class Fact:
    item_id: str
    part: str
    value: str
    norm: object
    compare: str
    source: Source
    sentence: str
    hedged: bool
    corrected: bool

    def evidence(self) -> Evidence:
        return self.source.cite(self.sentence)


_NUMBERED = re.compile(r"^\s*(?:q\.?|ans?\.?)?\s*\(?(\d{1,2})[.):\-]\s*(\S.*)$", re.I)
_TICK = re.compile(r"yes|y|x|✓|✔|√|\*|•|●", re.I)
_PARTIES = re.compile(r"(?:main |sub-? ?|by )?(?:owner|client|contractor|customer|employer|company|vendor|agency|supplier|hirer|us|you|bidder)(?:'?s)?(?: scope)?", re.I)
_SIDE_WORDS = re.compile(r"\b(?:you|your|yours|we|us|our|ours|client|contractor|owner|company|vendor|agency|by|from|free)\b|\?", re.I)


def _party_name(cell: str) -> bool:
    return bool(_PARTIES.fullmatch(cell))


def _party_columns(cells: list[str]) -> list[str]:
    """The header of a table that says who provides what. One of the two columns often has the customer's company name."""
    named = [c for c in cells if _party_name(c)]
    if len(named) >= 2:
        return cells
    other = [c for c in cells if c and not _party_name(c) and not _NOT_A_PARTY.search(c)]
    if len(named) == 1 and len(other) == 1 and not re.search(r"\d", other[0]):
        ours = bool(re.match(_US, re.sub(r"^(?:main |sub[- ]?)", "", named[0], flags=re.I), re.I))
        return ["Client" if c == other[0] else c for c in cells] if ours else cells
    return []


_NOT_A_PARTY = re.compile(r"\b(?:items?|descriptions?|particulars?|activit(?:y|ies)|facilit(?:y|ies)|sl|sr|s|no|nos|sno|remarks?|notes?|units?|uom|qty|quantity|rates?|amount|total|details?|scope|material|specification|size|make)\b", re.I)


def _questions(text: str) -> dict[str, str]:
    """Our numbered questions, by number. Words that name a side are left out, because in our message "you" is the customer."""
    out = {}
    for line in text.splitlines():
        if (m := _NUMBERED.match(line)) and len(m[2]) <= 200:
            out[m[1]] = re.sub(r"\s+", " ", _SIDE_WORDS.sub(" ", m[2])).strip(" :-.,")
    return out if len(out) >= 2 else {}


def customer_sources(conv: Conversation) -> list[Source]:
    """Text the customer wrote or attached. Our own messages are never evidence."""
    out, order_of, asked = [], {}, {}
    for n, m in enumerate(conv.messages):
        order_of[m.id] = n
        ref = Evidence(source_type="email", message_id=m.id)
        if m.ours:
            asked = _questions(m.text) or asked
        elif m.text.strip():
            numbered = [x[1] for line in m.text.splitlines() if (x := _NUMBERED.match(line))]
            # Only a message that is mostly a list of answers, so that a new numbered list is not mixed up with our questions.
            out.append(Source(n, m.text, ref, asked=asked if len(numbered) >= 2 and set(numbered) <= set(asked) else {}))
        if m.forwarded.strip():
            out.append(Source(n, m.forwarded, ref))
    ours = {m.id for m in conv.messages if m.ours and not m.forwarded.strip()}
    for d in conv.documents:
        if d.status not in READABLE or d.message_id in ours:
            continue
        soil = d.document_type == "soil" or len({m.group(0).lower() for s in d.segments for m in _SOIL.finditer(s.text)}) >= 3
        headers: dict = {}
        for s in d.segments:
            cells = [c.strip() for c in s.text.split("|")]
            if s.sheet and len(cells) >= 3 and (parties := _party_columns(cells)):
                headers[s.sheet] = parties
            out.append(Source(order_of.get(d.message_id, len(conv.messages)), s.text, Evidence(
                source_type="attachment", message_id=d.message_id, attachment_id=d.id, filename=d.filename, page=s.page, sheet=s.sheet, cell=s.cell), d, soil=soil, header=headers.get(s.sheet, [])))
    return out


_SOIL = re.compile(r"\b(?:bore ?holes?|spt|geotechnical|strat(?:a|um)|bearing capacity|n[- ]value|bore log)\b", re.I)


def off_topic(item: Item, source: Source, sentence: str) -> bool:
    """A sentence about a job that is over, or a figure in a soil report that describes the ground and not the piles."""
    return bool(not item.past_is_fine and T.other_job(sentence)) or bool(source.soil and item.needs_in_soil and not item.needs_in_soil.search(sentence))


def _group(m: re.Match) -> str:
    return next((v for v in m.groupdict().values() if v), m.group(0)).strip(" ,:-")


def _matches(pattern: re.Pattern, sentence: str):
    """All matches, trying again one character on, so a rejected match cannot hide a good one."""
    pos = 0
    while m := pattern.search(sentence, pos):
        yield m
        pos = m.start() + 1


_GRADE = re.compile(r"\b(?:[a-ce-z]|fe)$", re.I)


def _value_in(sentence: str, spec: Item | Part, anchors: re.Pattern | None) -> tuple[str, object] | None:
    if not spec.value or (anchors and not anchors.search(sentence)):
        return None
    for m in _matches(spec.value, sentence):
        if spec.exclude and spec.exclude.search(T.clause_around(sentence, m.start(), m.end())):
            continue
        value = _group(m)
        if _GRADE.search(sentence[:sentence.find(value, m.start())]) and value[:1].isdigit():
            continue  # the 30 of "M30" is a concrete grade
        norm = T.measure(spec.compare, value) if spec.compare else None
        limits = getattr(spec, "range", None)
        if limits and not (isinstance(norm, float) and limits[0] <= norm <= limits[1]):
            continue
        return value, norm
    return None


# ---- who provides what -------------------------------------------------------------------------------------------

_US = r"(?:you|your|yours|u|ur|contractor|contractors|sub-?contractor|vendor|bidder|agency|service provider|supplier)"
_CLIENT = r"(?:us|our|ours|we|client|customer|employer|developer|main contractor|principal|hirer)"
_WHO = rf"(?:the\s+)?(?P<{{n}}>{_US}|{_CLIENT}|owner|company)"
_VERB = r"(?:provide|supply|arrange|issue|make|bear|pay|give|take|organi[sz]e|furnish|bring|manage|put up|set up|construct|dispose|remove)"
_PARTY = re.compile("|".join([
    # names the side first: "Our scope: steel", "We will provide steel"
    rf"(?P<fwd1>\b{_WHO.format(n='w1')}(?:'s)?\s+(?:scope|side)\s*(?::|-|\bincludes?\b|\bcovers?\b|\bwill include\b))",
    rf"(?P<fwd2>\b{_WHO.format(n='w2')}\s+(?:will|shall|to|must|should|have to|has to|needs? to)\s+(?:also\s+)?{_VERB}\b)",
    # names the side last: "steel in our scope", "steel by you"
    rf"(?P<back1>\b{_WHO.format(n='w3')}(?:'s)?\s+(?:scope|side|end|account|cost|part|responsibility)\b"
    rf"|\b(?:scope|account|cost|responsibility) of\s+{_WHO.format(n='w9')}\b)",
    rf"(?P<back2>\b(?:by|from|with|on|to)\s+{_WHO.format(n='w4')}\b(?!\s+(?:scope|side|end|account|cost|part|responsibility)))",
    r"(?P<back3>\bfree[- ]?issue\b|\bfree of (?:cost|charge)\b|\bfoc\b|\bfree (?:for|to) (?:you|contractor)\b|[:|]\s*free\b)",
    # a form or table row: "Steel: client", "Bentonite | Agency"
    rf"(?P<back4>[:|]\s*{_WHO.format(n='w5')}(?:'s)?\b(?=\s*(?:$|[.,;|(]|at\b|to\s+\w|own\b)))",
    # Hindi in English letters: "hum denge", "hamari taraf se", "aapka", "aapko lana hoga"
    r"(?P<back5>\b(?P<w6>hum|ham|hamara|hamari|hamare|humara|humari|humare|aap|aapka|aapki|aapke|aapko)\b(?![^.,;]{0,25}\b(?:rate|quot\w+|bata\w*|confirm|check|dekh\w*|visit)\b))",
    r"(?P<back7>\b(?:considered|included?|inclusive|covered) in (?P<w7>your) (?:rates?|prices?|offer|quot\w+|scope)\b)",
    r"(?P<back8>\b(?P<w8>ours|yours)\b)",
]), re.I)


def _side(m: re.Match, hiring: bool) -> str | None:
    if m.group("back3"):
        return "client"
    who = next((m.group(g) for g in ("w1", "w2", "w3", "w4", "w5", "w6", "w7", "w8", "w9") if m.group(g)), "").lower()
    if m.group("w6"):
        return "us" if who.startswith("aap") else "client"
    if re.fullmatch(_US, who, re.I):
        return "us"
    if who == "owner":  # in hiring, the "owner" is the owner of the machine
        return "us" if hiring else "client"
    return "client" if who else None


_ADJACENT = re.compile(r"\s*(?:(?:,|and|&|or|aur)\s*[\w-]+\s*){0,3}(?:[:|]|-|yes|both|also|bhi)?\s*", re.I)
_BREAK = re.compile(r"[,;]|\b(?:while|but|whereas)\b", re.I)
_NOT_BEFORE = re.compile(r"\b(?:not|n't|never|neither)\s+(?:be\s+)?(?:\w+\s+){0,2}$", re.I)
SIDES = {"client": "In the client's scope", "us": "In our scope"}


def scope_sides(sentence: str, anchors: re.Pattern, hiring: bool, exclude: re.Pattern | None = None) -> set[str]:
    """Which side each mention of a thing belongs to. Two sides in the result means it is not clear."""
    found = set()
    # "not in your scope" says who does not provide it, which is not an answer.
    parties = [p for p in _PARTY.finditer(sentence) if not _NOT_BEFORE.search(sentence[:p.start()])]
    for a in anchors.finditer(sentence):
        if exclude and any(x.start() <= a.start() < x.end() for x in exclude.finditer(sentence)):
            continue
        best = None
        for p in parties:
            forward = bool(p.group("fwd1") or p.group("fwd2"))
            if p.group("fwd2") and p.start() >= a.end() and _ADJACENT.fullmatch(sentence[a.end():p.start()]):
                blocked, distance = False, 0  # "Water we will provide"
            elif forward and p.end() <= a.start():
                blocked = any(q is not p and p.end() <= q.start() < a.start() for q in parties)
                distance = a.start() - p.end()
            elif not forward and p.start() >= a.end():
                blocked = any(q is not p and a.end() <= q.start() < p.start() for q in parties)
                distance = p.start() - a.end()
            else:
                continue
            between = sentence[min(a.end(), p.end()):max(a.start(), p.start())]
            distance += 100 * len(_BREAK.findall(between))  # a side named in the same part of the sentence comes first
            if not blocked and (best is None or distance < best[0]):
                best = (distance, _side(p, hiring))
        if best and best[1]:
            found.add(best[1])
    return found


def names_a_side(sentence: str) -> bool:
    return bool(_PARTY.search(sentence))


_PEOPLE = re.compile(r"\b(?:we|us|our|ours|you|your|yours|u|ur|urs|i|my|mine|hum|ham|hamar\w+|humar\w+|mer[aei]|aap\w*|client|owner|contractor|agency|company|free)\b", re.I)


def hint(item: Item, sources: list[Source]) -> Evidence | None:
    """A sentence that may answer an item in words the rules cannot read for certain. A person should look at it. It proves nothing."""
    if not item.hints:
        return None
    for s in sources:
        if s.soil:
            continue
        for x in s.sentences:
            if item.hints.search(x) and not T.is_question(x) and not T.deferred(x) and not off_topic(item, s, x) and (item.kind != "scope" or _PEOPLE.search(x)):
                return s.cite(x)
    return None


# ---- documents ---------------------------------------------------------------------------------------------------

_NAMES = [
    ("boq", r"\bboq\b|bill.?of.?quantit|quantit(y|ies)|price.?schedule|schedule.?of.?rates"),
    ("soil", r"\bsoil\b|geo.?tech|bore.?(hole|log)|\bgt[ir]?r\b"),
    ("scope_matrix", r"scope.?matrix|responsibility.?matrix|division.?of.?(?:scope|responsibilit)|scope.?split"),
    ("drawing", r"\b(drg|dwg|drawings?|sketch|layout|ga|plan|section|elevation)\b|\.(dwg|dxf)$"),
    ("terms", r"terms|\bt&c\b|agreement|contract"),
    ("tender", r"tender|\bnit\b|\brf[qp]\b|enquiry|inquiry|specification|scope"),
]


def type_from_name(filename: str) -> str:
    """A guess from the file name. It only decides where to look, never that an item is answered."""
    name = re.sub(r"[_\-]+", " ", filename.lower())
    return next((t for t, p in _NAMES if re.search(p, name)), "other")


def document_matches(item: Item, doc: Document) -> tuple[int, Source | None]:
    """How many signs of the expected content a file holds, and the best place to show a person."""
    if doc.status not in READABLE or not item.markers:
        return 0, None
    hit, best, best_score = set(), None, 0
    for s in doc.segments:
        here = {n for n, m in enumerate(item.markers) if m.search(s.text)}
        hit |= here
        if len(here) > best_score:
            best_score = len(here)
            best = Source(0, s.text, Evidence(source_type="attachment", message_id=doc.message_id, attachment_id=doc.id,
                                              filename=doc.filename, page=s.page, sheet=s.sheet, cell=s.cell), doc)
    return len(hit), best


def marker_quote(item: Item, source: Source) -> str:
    """The line that shows most clearly what the document is."""
    lines = [re.sub(r"\s+", " ", x).strip() for x in source.text.splitlines() if x.strip()]
    return max(lines, key=lambda x: (sum(bool(m.search(x)) for m in item.markers), -len(x)), default="")[:300]


# ---- scanning ----------------------------------------------------------------------------------------------------

def scan(item: Item, sources: list[Source]) -> list[Fact]:
    """Every usable statement of an item. Questions and "we will send it later" are left out."""
    facts: list[Fact] = []
    hiring = item.checklist == "hiring"
    about = [x.anchors for x in (item, *item.parts) if x.anchors]
    for s in sources:
        for sentence in s.sentences:
            if not any(p.search(sentence) for p in about) or off_topic(item, s, sentence):
                continue
            if item.kind == "scope":
                facts += _scan_scope(item, s, sentence, hiring)
                continue
            for spec in item.parts or (item,):
                hit = _value_in(sentence, spec, spec.anchors)
                if not hit or T.is_question(sentence, has_value=bool(spec.compare)) or (T.deferred(sentence) and not item.negative_is_answer):
                    continue
                facts.append(Fact(item.id, getattr(spec, "id", "") if item.parts else "", hit[0], hit[1], spec.compare, s, sentence,
                                  T.hedged(sentence), bool(T.CORRECTED.search(sentence))))
    return facts


def _scan_scope(item: Item, s: Source, sentence: str, hiring: bool) -> list[Fact]:
    if not item.anchors or not item.anchors.search(sentence) or T.is_question(sentence):
        return []
    out = []
    if T.deferred(sentence):
        return []
    specs = [(p.id, p) for p in item.parts] or [("", item)]
    for part_id, spec in specs:
        if getattr(spec, "mention", False):  # a place or distance, not a side
            if spec.anchors.search(sentence):
                out.append(Fact(item.id, part_id, sentence[:120], None, "", s, sentence, T.hedged(sentence, "scope"), False))
            continue
        sides = scope_sides(sentence, spec.anchors, hiring, item.exclude)
        for side in sides:
            out.append(Fact(item.id, part_id, SIDES[side], side, "choice", s, sentence, T.hedged(sentence, "scope"), bool(T.CORRECTED.search(sentence))))
    return out


@dataclass
class Conflict:
    part: str
    first: Fact
    second: Fact


def resolve(facts: list[Fact]) -> tuple[list[Fact], list[Conflict]]:
    """Applies corrections, then reports what still disagrees between sources.

    Two values inside one message or file are not a conflict: a job can have piles of two sizes.
    """
    current, conflicts = [], []
    for part in dict.fromkeys(f.part for f in facts):
        group = [f for f in facts if f.part == part]
        by_source: dict[str, list[Fact]] = {}
        for f in sorted(group, key=lambda f: f.source.order):
            by_source.setdefault(f.source.key, []).append(f)
        kept: list[list[Fact]] = []
        for these in by_source.values():
            correction = [f for f in these if f.corrected]
            if correction and kept:
                kept = [correction]
                continue
            kept.append(these)
        for a, b in zip(kept, kept[1:]):
            if all(not T.same(x.compare, x.norm, y.norm) for x in a for y in b if x.compare):
                if any(x.compare and x.norm is not None for x in a) and any(y.compare and y.norm is not None for y in b):
                    conflicts.append(Conflict(part, a[0], b[0]))
        for these in kept:
            sides = {f.norm for f in these if f.compare == "choice" and f.norm in SIDES}
            if len(sides) > 1:
                two = [next(f for f in these if f.norm == s) for s in sorted(sides)]
                conflicts.append(Conflict(part, two[0], two[1]))
        current += [f for these in kept for f in these]
    return current, conflicts


def mentions_attached(item: Item, sources: list[Source]) -> Source | None:
    """An email that says the document is attached. This is a claim to check, not proof."""
    attached = re.compile(r"\b(attach(ed|ment)?|enclos(ed|ure)|herewith|pfa|find (the )?(below|link)|download|link)\b|https?://", re.I)
    return next((s for s in sources if s.document is None for x in s.sentences if item.anchors and item.anchors.search(x) and attached.search(x)
                 and not T.deferred(x) and not T.is_question(x)), None)
