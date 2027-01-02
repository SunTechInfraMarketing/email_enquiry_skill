"""Language tests used to judge evidence. No AI is involved here."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "−": "-", "\u00a0": " ", "\u200b": None, "\ufeff": None})


_RUNS = [(re.compile(r"\r\n?"), "\n"), (re.compile(r"[^\S\n]{40,}"), "    "), (re.compile(r"\n(?:[^\S\n]*\n){3,}"), "\n\n\n"), (re.compile(r"([^\s])\1{79,}"), r"\1\1\1"), (re.compile(r"(\S{1000})\S+"), r"\1")]


def tidy(s: str) -> str:
    """Shortens endless runs of spaces, empty lines or one character, and endless words. They carry no meaning, and only slow a reader down."""
    for pattern, by in _RUNS:
        s = pattern.sub(by, s)
    return s


def squash(s: str) -> str:
    """Lower case, single spaces and plain punctuation, so that quotes can be compared."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s or "").translate(_QUOTES)).strip().lower()


_BULLET = re.compile(r"(?:(?<=\s)|^)[-*•▪●☐|](?=\s|$)")


def plain(s: str) -> str:
    """Like squash, without list marks, so that a quote of a list still matches the list."""
    return re.sub(r"\s+", " ", _BULLET.sub(" ", squash(s))).strip()


# The person says the information will come later, or does not exist yet.
DEFERRED = re.compile(
    r"\b(t\.?b\.?[dcan]\.?|to be (?:confirmed|decided|shared|advised|finali[sz]ed|intimated|informed|submitted|notified|ascertained|determined)"
    r"|(?:will|shall|would|'ll)\s+(?:also\s+|be\s+)?(?:shar(?:e|ed)|sen[dt]|forward(?:ed)?|confirm(?:ed)?|submit(?:ted)?|revert|update|intimated?|inform(?:ed)?|advised?|finali[sz]ed?|decided?|communicated?|let you know|follow)"
    r"|under (?:preparation|review|finali[sz]ation)|awaited|awaiting|yet to|not yet|pending|in due course|at a later (?:date|stage)|later on"
    r"|(?:share|send|provide|confirm)(?:ed|d)? (?:it |this |the same |you )?(?:later|shortly|soon|separately)"
    r"|(?:is|are|was|were|has|have)?\s*(?:not|n't)\s+(?:been\s+)?(?:available|ready|finali[sz]ed|decided|known|received|done|conducted|carried out|prepared|fixed|confirmed|attached|enclosed|included)"
    r"|do(?:es)? not have|don't have|not with us|unknown|no information)\b", re.I)

# The person is asking us, not telling us.
_REQUEST = re.compile(
    r"\bwhether\b|\b(?:tell|know|say|check|confirm) (?:me |us )?if\b|\b(?:please|kindly|pls|plz|pl\.?|request(?:ed)? (?:you )?to|need you to|want you to|let us (?:know|have))\b[^.;\n]{0,25}?"
    r"\b(?:share|send|provide|confirm|advi[sc]e|inform|mention|submit|specify|know|give|indicate|state|clarify|furnish|tell)\b"
    r"|\b(?:what|which|when|who|how (?:much|many|long))\b.{0,80}\b(?:is|are|do|does|will|would|can|should)\s+(?:you|your)\b"
    r"|\b(?:share|send|confirm|advi[sc]e|provide|mention) your\b"
    r"|\b(?:kya|kaun|kitn[aei]|kab|kahan)\b|\b(?:rate|price|quotation)s?\b[^.;\n]{0,15}\b(?:bhej|bata|batao|do|de|dijiye)\b", re.I)

# "Please send your best offer for piling at Pune" asks for an offer. It tells us the place.
_ASKS_FOR_OFFER = re.compile(
    r"\b(?:please|kindly|pls|plz)?\s*(?:share|send|submit|provide|give|forward|mail|quote)\s+(?:us |me |in )?(?:your |ur |the |a |an )?(?:(?:best|lowest|most|competitive|detailed|earliest|final|rough|techno-?commercial|sealed|possible)\s+){0,4}"
    r"(?:quot(?:e|es|ation|ations)|offers?|bids?|proposals?|rates?|prices?)\b", re.I)

# The value may still change.
HEDGED = re.compile(
    r"(?:\bapprox(?:imate(?:ly)?)?\b|\b(?:about|around|say|nearly|almost|ca\.?|circa)\s+(?:rs\.?\s*)?\d|\baround (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\b(?:expect|hope|plan|target)(?:s|ing)? to\b|\broughly\b|\btentative(?:ly)?\b|\blikely\b|\bexpected\b|\bprobabl[ey]\b"
    r"|\b(?:may|might|could) (?:be|vary|change|increase|decrease|differ|need|require)\b|\bcan (?:vary|change|increase|decrease|differ)\b|\bsubject to\b|\bprovisional(?:ly)?\b|\bpreliminary\b|\bestimated?\b|\bplus[- ]minus\b|±|\+/-"
    r"|\bas of now\b|\bif\b|\bunless\b|\bdepend(?:s|ing)?\b|\bor so\b|\bnegotiable\b|\bhopefully\b|\b(?:after|post) (?:holi|diwali|dussehra|navratri|eid|ganpati|pongal|monsoons?|rains?)\b|\b(?:holi|diwali|dussehra|navratri|eid|ganpati|pongal|barish|monsoon) ke baad\b|\bplanned\b|\bproposed (?:date|start|schedule|duration|period|time)|लगभग|संभवतः)", re.I)

UP_TO = re.compile(r"\b(?:upto|up to)\s+(?:rs\.?\s*)?\d", re.I)


def hedged(sentence: str, kind: str = "") -> bool:
    """Whether the value may still change. "Lead up to 2 km" is a limit, but "depth up to 20 m" leaves the depth open."""
    return bool(HEDGED.search(sentence)) or (kind != "scope" and bool(UP_TO.search(sentence)))


# A later message says it replaces an earlier one.
CORRECTED = re.compile(
    r"\b(revis(?:ed|ion)|correct(?:ion|ed)|corrigendum|amend(?:ed|ment)|instead of|in place of|please read|read as|changed? (?:to|from)|updated?|supersed\w*|ignore (?:the |our |my )?(?:earlier|previous|last)"
    r"|(?:earlier|previous) (?:mail|email|message|figure|value|one) (?:is|was|had|stands)|(?:is|should be|now) now|now (?:is|be|stands|has to be|needs to be)|and not|not \d)\b", re.I)

# About a job that is over, or someone else's. Its figures say nothing about this enquiry.
OTHER_JOB = re.compile(
    r"\b(?:you|we|they|i) (?:had|have|'ve|'d) (?:also |already |earlier |previously )?(?:done|executed|completed|hired|taken|worked|used|paid|engaged|finished)\b"
    r"|(?<!like )(?<!as )\blast (?:year|time)\b|\b(?:previous|earlier|old|another|other|past|completed) (?:jobs?|projects?|sites?|orders?|contracts?|works?|part(?:y|ies))\b"
    r"|\bour last (?:job|project|site|order)\b|\bpichh?l[ie] (?:baar|saal|kaam)\b", re.I)

# "1 no. crane" and "no. of piles" are counts, not refusals.
NEGATED = re.compile(r"(?<!\d )(?<!\d)\bno\b(?!\.?\s*(?:\d|of\b))|\b(not|nil|none|without|never|n't)\b", re.I)

_ABBREVIATIONS = "".join(rf"(?<!\b{re.escape(a)}\.)" for a in ('Rs', 'rs', 'No', 'no', 'Nos', 'nos', 'dia', 'Dia', 'approx', 'Approx', 'Mr', 'Dr', 'Ms', 'Mrs', 'Ltd', 'Pvt', 'i.e', 'e.g', 'drg', 'Drg', 'min', 'max', 'St', 'Smt', 'Er',
                                                                     'mtr', 'mtrs', 'incl', 'excl', 'reqd', 'qty', 'Dist', 'dist', 'Dept', 'dept', 'dtd', 'Vill', 'vill', 'Tal', 'Sr', 'vs', 'Pl', 'pl', 'Dt', 'Retn'))
# A capital letter starts a sentence. Many people write without capitals, so a full word before the stop is enough too.
_SPLIT = re.compile(_ABBREVIATIONS + r"(?:(?<=[.!?।;])\s+(?=[\"'(]?[A-Z0-9\u0900-\u097F])|(?<=[a-z]{3}[.!?;])\s+(?=[a-z]{1,}))")
LIST_ITEM = re.compile(r"^(?:[-*•▪●☐]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+")


MAX_SENTENCE = 800


def sentences(text: str) -> list[str]:
    """Splits text into sentences. A heading that ends with ":" stays with the line after it."""
    out: list[str] = []
    carry = ""
    lines = [x for raw in (text or "").splitlines() if (x := re.sub(r"\s+", " ", raw).strip())]
    for n, line in enumerate(lines):
        bare = LIST_ITEM.sub("", line)
        if carry:
            bare, carry = f"{carry} {bare}", ""
        # A heading: it ends with a colon, or it is short and a list follows.
        if len(bare) < 60 and (re.search(r"[:\-–]$", bare) or (bare == line and len(bare) < 40 and "|" not in bare and re.search(r"\w$", bare) and n + 1 < len(lines) and re.match(r"\(?a[.)]\s", lines[n + 1]))):
            carry = bare
            continue
        for p in _SPLIT.split(bare):
            # Very long lines are cut so that no pattern has to run over them.
            out.extend(p[i:i + MAX_SENTENCE].strip() for i in range(0, len(p), MAX_SENTENCE) if p.strip())
    if carry:
        out.append(carry)
    return out


def clause_around(sentence: str, start: int, end: int) -> str:
    """The part of a sentence, between commas or "and", that holds one value."""
    left = max((m.end() for m in re.finditer(r",\s|;|\s(?:and|but|while|whereas)\s|\|", sentence) if m.end() <= start), default=0)
    right = min((m.start() for m in re.finditer(r",\s|;|\s(?:and|but|while|whereas)\s|\|", sentence) if m.start() >= end), default=len(sentence))
    return sentence[left:right]


@lru_cache(20_000)
def deferred(sentence: str) -> bool:
    return bool(DEFERRED.search(sentence))


@lru_cache(20_000)
def other_job(sentence: str) -> bool:
    return bool(OTHER_JOB.search(sentence))


@lru_cache(20_000)
def is_question(sentence: str, has_value: bool = False) -> bool:
    if "?" in sentence:
        return True
    return bool(_REQUEST.search(_ASKS_FOR_OFFER.sub(" ", sentence))) and not has_value


_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
          "fifteen": 15, "eighteen": 18, "twenty": 20, "thirty": 30, "single": 1, "double": 2, "half": 0.5}


_HINDI = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6}
_UNIT = r"(?=\s+(?:days?|weeks?|months?|years?|din|haft[ae]|mahin[ae])\b)"


def digits(text: str) -> str:
    """ "six months" and "do mahine" with figures. Only before a unit of time, because "do" is also an English word."""
    return re.sub(rf"\b({'|'.join([*_WORDS, *_HINDI])})\b{_UNIT}", lambda m: f"{({**_WORDS, **_HINDI})[m[1].lower()]:g}", text, flags=re.I)


_GRADE = re.compile(r"\b(?:[a-ce-z]|fe)\d[\d.]*")


def numbers(text: str, grades: bool = True) -> set[float]:
    """All numbers in the text. Number words count too. grades=False leaves out names such as M30 and Fe500, which are not amounts."""
    t = digits(squash(text)).translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    if not grades:
        t = _GRADE.sub(" ", t)
    found = {round(float(n.replace(",", "")), 4) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", t) if n.replace(",", "")}
    return found | {float(v) for w, v in _WORDS.items() if re.search(rf"\b{w}\b", t)}


_STOP = set("the a an of to in on at by for and or is are be was will shall with from as this that it its our your we you us their per not no any all has have been client customer contractor scope side".split())


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W\d_]{3,}", squash(text)) if w not in _STOP}


def covered(value: str, sentence: str) -> bool:
    """Whether every word of the value is in the sentence. "Boring" and "bored" count as the same word."""
    stems = lambda s: {re.sub(r"(?:ing|ed|es|e|s)$", "", w)[:6] if len(w) > 3 else w for w in words(s)}  # noqa: E731
    return stems(value) <= stems(sentence)


_MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def parse_date(text: str) -> tuple | None:
    """(year, month, day), with None for what is not stated. Word dates give a one-item tuple."""
    t = squash(text)
    if re.search(r"\bimmediate", t):
        return ("immediate",)
    if m := re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b", t):
        year = int(m[3])
        return (year + 2000 if year < 100 else year, int(m[2]), int(m[1]))
    month = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{month}\.?,?\s*(\d{{4}})?", t):
        return (int(m[3]) if m[3] else None, _MONTHS[m[2]], int(m[1]))
    if m := re.search(rf"\b(first|second|third|last|1st|2nd|3rd|4th) week of {month}", t):
        return (None, _MONTHS[m[2]], None)
    if m := re.search(rf"\b(?:early|mid|end of|beginning of|start of|around|by|from|in)\s+{month}\b(?!\s*\d)|\b{month}\s+(?:end|beginning|mid)\b", t):
        return (None, _MONTHS[m[1] or m[2]], None)
    if m := re.search(rf"\b{month}\.?\s+(?:(\d{{1,2}})(?:st|nd|rd|th)?,?\s+)?(\d{{4}})", t):
        return (int(m[3]), _MONTHS[m[1]], int(m[2]) if m[2] else None)
    return None


_LENGTH = {"mm": 1, "cm": 10, "m": 1000, "mtr": 1000, "mtrs": 1000, "metre": 1000, "metres": 1000, "meter": 1000, "meters": 1000, "ft": 304.8, "feet": 304.8}
_TIME = {"day": 1, "days": 1, "week": 7, "weeks": 7, "month": 30, "months": 30, "year": 365, "years": 365, "din": 1, "hafta": 7, "hafte": 7, "mahina": 30, "mahine": 30}


def measure(kind: str, text: str) -> float | str | tuple | None:
    """Puts a value into one unit so that two sources can be compared. None if it cannot be read."""
    t = squash(text)
    if kind == "date":
        return parse_date(t)
    if kind == "choice":
        if re.search(r"\bflexible\b", t):
            return "flexible"
        if re.search(r"\b(double|two|both|dono|2)[- ]?shift|round the clock|24\s*[x/]\s*7|\b2[0-4]\s*(hours?|hrs?)", t):
            return "double"
        if re.search(r"\b(single|one|general|day|night|1)[- ]?shift|\b([6-9]|1[0-2])\s*(hours?|hrs?)", t):
            return "single"
        return None
    if re.search(r"\b(nil|none|(?<!\d )(?<!\d)no(?!\.?\s*(?:\d|of\b))|without|not (required|applicable)|exempted)\b", t):
        return 0.0
    t = digits(t)
    m = re.search(r"([+-]?)\)?\s*(\d[\d,]*(?:\.\d+)?)\s*(%|[a-z]+)?", t)
    if not m:
        return None
    n, unit = float(m[2].replace(",", "")), (m[3] or "")
    if kind == "mm":
        if unit and unit not in _LENGTH:
            unit = ""
        value = n * _LENGTH.get(unit, 1 if n >= 100 else 1000)  # without a unit, "600" is in mm and "15" in metres
        return -value if m[1] == "-" else value
    if kind == "days":
        unit = next((u for u in re.findall(r"[a-z]+", t) if u in _TIME), "")
        return n * _TIME[unit] if unit else None
    if kind == "tonne":
        return n / 9.81 if unit == "kn" else n
    return n  # percent, count


_KINDS = {"%": "percent", "percent": "percent", **dict.fromkeys(_LENGTH, "mm"), **dict.fromkeys(_TIME, "days"), **dict.fromkeys("t mt ton tons tonne tonnes kn".split(), "tonne"), **dict.fromkeys("cum sqm kg kva hp".split(), "other")}
_FITS = {"mm": {"mm"}, "days": {"days"}, "tonne": {"tonne"}, "percent": {"percent"}, "count": {"days"}, "date": {"days"}, "choice": {"days"}}


def fits(kind: str, value: str) -> bool:
    """Whether the units in a value can belong to this kind of item. "500 mm" is never a start date."""
    units = {_KINDS[u] for u in re.findall(r"\d\s*\)?\s*(%|[a-z]+)", squash(value)) if u in _KINDS}
    return not kind or units <= _FITS.get(kind, units)


def same(kind: str, a, b) -> bool:
    """Whether two measured values agree."""
    if a is None or b is None:
        return True  # nothing to compare
    if kind == "date":
        if len(a) == 1 or len(b) == 1:
            return a == b
        return all(x is None or y is None or x == y for x, y in zip(a, b))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    tolerance = 0.05 if kind == "days" else 0.03 if kind == "tonne" else 0.005
    return abs(a - b) <= max(abs(a), abs(b)) * tolerance + 1e-9
