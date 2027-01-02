"""Loads and validates the checklist definition. Nothing else defines checklist items."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ID = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
KINDS = {"value", "text", "document", "scope", "decision", "internal"}
CATEGORIES = {"technical", "commercial", "documentation", "operational"}
COMPARE = {"", "mm", "days", "tonne", "percent", "count", "date", "choice"}
MAX_ITEMS = 300


class ChecklistError(ValueError):
    """The checklist definition is invalid. The message says what to fix."""


def _compile(patterns) -> re.Pattern | None:
    if not patterns:
        return None
    text = patterns if isinstance(patterns, str) else "|".join(f"(?:{p})" for p in patterns)
    try:
        return re.compile(text, re.I)
    except re.error as e:
        raise ChecklistError(f"This pattern is not valid: {text[:60]} ({e})") from None


@dataclass(frozen=True)
class Part:
    """One fact inside an item that asks for several, such as diameter and depth."""
    id: str
    label: str
    anchors: re.Pattern | None
    value: re.Pattern | None = None
    compare: str = ""
    exclude: re.Pattern | None = None
    range: tuple[float, float] | None = None
    mention: bool = False  # in a scope item: a place or distance rather than who provides it


@dataclass(frozen=True)
class Item:
    id: str
    label: str
    checklist: str
    category: str
    kind: str
    visibility: str
    required: bool
    question: str
    shared: str  # items with the same value are asked once
    scope_name: str = ""
    separate_question: bool = False
    negative_is_answer: bool = False
    compare: str = ""
    anchors: re.Pattern | None = None
    value: re.Pattern | None = None
    exclude: re.Pattern | None = None
    document_type: str = ""
    markers: tuple[re.Pattern, ...] = ()
    min_markers: int = 0
    parts: tuple[Part, ...] = ()
    may_be_in: frozenset[str] = frozenset()
    needs_in_soil: re.Pattern | None = None  # a soil report gives borehole depths too, so its sentences must also match this
    hints: re.Pattern | None = None  # everyday words for this item. They never prove it, they only show a person where to look
    past_is_fine: bool = False  # a sentence about finished work can answer this item

    @property
    def internal(self) -> bool:
        return self.visibility == "internal"


@dataclass(frozen=True)
class Checklist:
    id: str
    label: str
    signals: re.Pattern | None
    items: tuple[Item, ...]


@dataclass(frozen=True)
class ChecklistSet:
    version: str
    checklists: tuple[Checklist, ...]
    notes: tuple[dict, ...] = ()
    raw: dict = field(default_factory=dict, repr=False, compare=False)

    def get(self, checklist_id: str) -> Checklist:
        for c in self.checklists:
            if c.id == checklist_id:
                return c
        raise ChecklistError(f"Unknown checklist: {checklist_id}")

    def items(self, checklist_ids=None) -> list[Item]:
        wanted = None if checklist_ids is None else set(checklist_ids)
        return [i for c in self.checklists if wanted is None or c.id in wanted for i in c.items]

    def item(self, item_id: str) -> Item:
        for i in self.items():
            if i.id == item_id:
                return i
        raise ChecklistError(f"Unknown checklist item: {item_id}")


def _item(raw: dict, definitions: dict, checklist_id: str) -> Item:
    name = raw.get("define")
    if name and name not in definitions:
        raise ChecklistError(f"{raw.get('id')}: there is no shared definition called '{name}'.")
    d = {**definitions.get(name, {}), **raw}
    item_id = d.get("id", "")
    if not isinstance(item_id, str) or not ID.match(item_id):
        raise ChecklistError(f"'{item_id}' is not a valid ID. Use the form checklist.item_name, in lower case.")
    if item_id.split(".")[0] != checklist_id:
        raise ChecklistError(f"{item_id} is in the '{checklist_id}' checklist, so its ID must start with '{checklist_id}.'")
    label = str(d.get("label", "")).strip()
    if not label:
        raise ChecklistError(f"{item_id} has no label.")
    kind, category, compare = d.get("kind", "text"), d.get("category", "technical"), d.get("compare", "")
    visibility = d.get("visibility", "client")
    for value, allowed, what in ((kind, KINDS, "kind"), (category, CATEGORIES, "category"), (compare, COMPARE, "compare"), (visibility, {"client", "internal"}, "visibility")):
        if value not in allowed:
            raise ChecklistError(f"{item_id}: '{value}' is not a valid {what}.")
    internal = visibility == "internal"
    question = str(d.get("question", "")).strip()
    if internal and question:
        raise ChecklistError(f"{item_id} is internal, so it cannot have a question for the client.")
    if not internal and not question:
        question = f"Please confirm: {label}."
    parts = tuple(
        Part(id=p["id"], label=p.get("label", p["id"]), anchors=_compile(p.get("anchors")), value=_compile(p.get("value_pattern")),
             compare=p.get("compare", ""), exclude=_compile(p.get("exclude")), range=tuple(p["range"]) if p.get("range") else None,
             mention=bool(p.get("mention", False)))
        for p in d.get("parts", []))
    return Item(
        id=item_id, label=label, checklist=checklist_id, category=category, kind=kind, visibility=visibility,
        required=bool(d.get("required", not internal)), question=question, shared=d.get("shared", name or item_id),
        scope_name=d.get("scope_name", ""), separate_question=bool(d.get("separate_question", False)),
        negative_is_answer=bool(d.get("negative_is_answer", False)), compare=compare,
        anchors=_compile(d.get("anchors")), value=_compile(d.get("value_pattern")), exclude=_compile(d.get("exclude")), hints=_compile(d.get("hints")),
        document_type=d.get("document_type", ""), markers=tuple(_compile(m) for m in d.get("markers", [])),
        min_markers=int(d.get("min_markers", 0)), parts=parts, may_be_in=frozenset(d.get("may_be_in", [])), needs_in_soil=_compile(d.get("needs_in_soil")),
        past_is_fine=bool(d.get("past_is_fine", False)))


def parse(raw: dict) -> ChecklistSet:
    """Turns the JSON definition into checked objects. Raises ChecklistError on any problem."""
    try:
        return _parse(raw)
    except (AttributeError, TypeError, KeyError, IndexError):
        raise ChecklistError("This file does not have the structure of a checklist.") from None


def _parse(raw: dict) -> ChecklistSet:
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise ChecklistError("This is not a version 1 checklist file.")
    checklists, seen = [], set()
    for c in raw.get("checklists", []):
        cid = c.get("id", "")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", str(cid)):
            raise ChecklistError(f"'{cid}' is not a valid checklist ID.")
        if cid in {x.id for x in checklists}:
            raise ChecklistError(f"The checklist ID '{cid}' is used twice.")
        items, labels = [], set()
        for r in c.get("items", []):
            item = _item(r, raw.get("definitions", {}), cid)
            if item.id in seen:
                raise ChecklistError(f"The item ID '{item.id}' is used twice.")
            if item.label.casefold() in labels:
                raise ChecklistError(f"'{item.label}' appears twice in the {c.get('label', cid)} checklist.")
            seen.add(item.id)
            labels.add(item.label.casefold())
            items.append(item)
        if not items:
            raise ChecklistError(f"The checklist '{cid}' has no items.")
        checklists.append(Checklist(id=cid, label=str(c.get("label", cid)), signals=_compile(c.get("signals")), items=tuple(items)))
    if not checklists:
        raise ChecklistError("The file has no checklists.")
    if len(seen) > MAX_ITEMS:
        raise ChecklistError(f"A checklist file can have at most {MAX_ITEMS} items.")
    notes = [n for n in raw.get("notes", []) if all(i in seen for i in n.get("items", []))]  # a note goes when its item goes
    return ChecklistSet(version=str(raw.get("version", "")), checklists=tuple(checklists), notes=tuple(notes), raw=raw)


def load(path: Path) -> ChecklistSet:
    try:
        return parse(json.loads(Path(path).read_text(encoding="utf-8")))
    except json.JSONDecodeError as e:
        raise ChecklistError(f"{Path(path).name} is not valid JSON (line {e.lineno}).") from None


def _slug(text: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", text.lower())).strip("_")[:40] or "item"


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def from_legacy_text(text: str, base: ChecklistSet) -> tuple[dict, list[str]]:
    """Converts the old "# Heading" text format. Known lines keep their permanent ID; new lines get one.

    Returns the new definition and a list of notes about what could not be matched.
    """
    notes, out, used = [], [], set()
    current: dict | None = None
    known_lists = {_key(c.label): c for c in base.checklists}
    base_raw = {c["id"]: c for c in base.raw["checklists"]}
    base_items = {r["id"]: r for c in base.raw["checklists"] for r in c["items"]}
    for line in (x.strip() for x in text.splitlines()):
        if not line:
            continue
        if line.startswith("#"):
            name = line.lstrip("# ").strip() or "Checklist"
            match = known_lists.get(_key(name))
            cid = match.id if match else _slug(name)
            if any(c["id"] == cid for c in out):
                raise ChecklistError(f"The checklist '{name}' appears twice.")
            current = {"id": cid, "label": name, "signals": base_raw[cid].get("signals", []) if match else [re.escape(name)], "items": []}
            if not match:
                notes.append(f"'{name}' is a new checklist. It is chosen only when an email uses that name.")
            out.append(current)
            continue
        if current is None:
            raise ChecklistError("The checklist must start with a # heading.")
        label = re.sub(r"^(?:[-*•☐□]|\d+[.)])\s*", "", line)
        clean = re.sub(r"^\(find out\)\s*", "", label, flags=re.I)
        internal = clean != label
        match = next((i for c in base.checklists if c.id == current["id"] for i in c.items if _key(i.label) == _key(clean)), None)
        if match:
            raw = dict(base_items[match.id])
            if match.internal != internal:
                raw["visibility"] = "internal" if internal else "client"
                raw["question"] = "" if internal else match.question
                if not internal and match.kind == "internal":
                    raw["kind"] = "text"
        else:
            item_id = f"{current['id']}.{_slug(clean)}"
            while item_id in used:
                item_id += "_x"
            words = [w for w in re.findall(r"\w{4,}", clean.lower())][:4]
            raw = {"id": item_id, "label": clean, "category": "operational", "kind": "internal" if internal else "text",
                   "visibility": "internal" if internal else "client", "question": "" if internal else f"Please confirm: {clean}.",
                   "anchors": [rf"\b{re.escape(w)}" for w in words]}
            notes.append(f"'{clean}' is a new item with the ID {item_id}.")
        if raw["id"] in used:
            notes.append(f"'{clean}' was listed twice. The second one was left out.")
            continue
        used.add(raw["id"])
        current["items"].append(raw)
    raw_set = {"schema_version": 1, "version": f"{base.version}+custom", "source": "Converted from the extension's old settings.",
               "definitions": base.raw.get("definitions", {}), "checklists": out, "notes": []}
    parse(raw_set)
    return raw_set, notes


def public_view(s: ChecklistSet) -> dict:
    """What the interfaces show. Patterns are left out because they are of no use there."""
    return {"version": s.version, "notes": list(s.notes), "checklists": [
        {"id": c.id, "label": c.label, "items": [
            {"id": i.id, "label": i.label, "category": i.category, "required": i.required, "visibility": i.visibility, "question": i.question}
            for i in c.items]} for c in s.checklists]}
