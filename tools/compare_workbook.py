"""Reconciles "Email Check List.xlsx" with data/checklist.json, cell by cell. Changes nothing unless --write is given.

    python tools/compare_workbook.py "path/to/Email Check List.xlsx"           show the result
    python tools/compare_workbook.py "path/to/Email Check List.xlsx" --write   also write docs/CHECKLIST_RECONCILIATION.md

Every item in checklist.json records the cell it came from and the exact text. A cell that is new, changed or gone fails.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from enquiry_mail import checklist  # noqa: E402

COLUMNS = {"checkifavailable": "Check if available", "fiindout": "Find out", "findout": "Find out", "notes": "Notes"}


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def read(path: Path, labels: dict[str, str]) -> list[dict]:
    """Every item in the workbook: section, number, column, cell and exact text."""
    rows, section, columns = [], "", {}
    for sheet in load_workbook(path, data_only=True).worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                text = str(cell.value) if cell.value is not None else ""
                if not re.search(r"[A-Za-z]", text) or (cell.column == 1 and re.fullmatch(r"\d+\.[a-z]", text)):
                    continue
                if plain(text) in labels:
                    section = labels[plain(text)]
                elif plain(text) in COLUMNS:
                    columns[cell.column] = COLUMNS[plain(text)]
                else:
                    rows.append({"section": section, "number": str(sheet.cell(cell.row, 1).value or ""), "column": columns.get(cell.column, ""), "cell": cell.coordinate, "text": text})
    return rows


def reconcile(path: Path, definition: Path = ROOT / "data/checklist.json") -> tuple[list[dict], list[str]]:
    lists = checklist.load(definition)
    raw = {i["id"]: i.get("workbook", []) for c in lists.raw["checklists"] for i in c["items"]}
    known = {(w["cell"], w["text"]): (item_id, w.get("change", "")) for item_id, ws in raw.items() for w in ws}
    rows, problems, first = read(path, {plain(c.label): c.id for c in lists.checklists}), [], {}
    for r in rows:
        item_id, change = known.pop((r["cell"], r["text"]), ("", ""))
        if not item_id or item_id.split(".")[0] != r["section"]:
            r.update(id="", label="", status="MISSING", use="", change="")
            problems.append(f"{r['cell']} '{r['text']}' is in the workbook but not on our checklist.")
            continue
        item = lists.item(item_id)
        r.update(id=item_id, label=item.label, status="Modified" if change else "Preserved", change=change, use="Internal check" if item.internal else "Customer question")
        if item_id in first:
            r.update(status="Duplicate", change=f"Same item as {first[item_id]}. Kept as one question")
        first.setdefault(item_id, r["cell"])
    problems += [f"{item_id} says it comes from {cell} '{text}', which is not in the workbook." for (cell, text), (item_id, _) in known.items()]
    problems += [f"{item_id} has no source in the workbook." for item_id, ws in raw.items() if not ws]
    return rows, problems


def report(rows: list[dict], problems: list[str], definition: Path = ROOT / "data/checklist.json") -> str:
    lists, count = checklist.load(definition), lambda s: sum(r["status"] == s for r in rows)
    out = ["# Checklist reconciliation", "", "Written by `tools/compare_workbook.py` from the original `Email Check List.xlsx`. Don't edit it by hand.", "",
           f"The workbook has **{len(rows)} entries**. {count('Preserved')} are preserved word for word apart from capitals and punctuation, {count('Modified')} have changed wording, {count('Duplicate')} repeats another entry, and **{count('MISSING')} are missing**. They make {len(lists.items())} checklist items.", "",
           "\"Modified\" is about wording only. The exact original text is kept with each item in `data/checklist.json`."]
    for c in lists.checklists:
        mine = [r for r in rows if r["section"] == c.id]
        out += ["", f"## {c.label}: {len(mine)} entries", "", "| No. | Cell | Original text | Workbook column | Our ID | Our wording | Used as | Status | What changed |", "|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {r['number']} | {r['cell']} | {r['text'].strip()} | {r['column']} | `{r['id']}` | {r['label']} | {r['use']} | {r['status']} | {r['change']} |" for r in mine]
    out += ["", "## Duplicate, unclear or inconsistent entries", "", "| Items | Kind | What we found, and what we did |", "|---|---|---|"]
    out += [f"| {', '.join(f'`{i}`' for i in n['items'])} | {n['issue'].capitalize()} | {n['note']} |" for n in lists.raw["notes"]]
    out += ["", "## Problems", "", *([f"- {p}" for p in problems] or ["None. Every workbook entry has an item, and every item has a workbook entry."]), ""]
    return "\n".join(out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    file = Path(args[0]) if args else ROOT / "data/Email Check List.xlsx"
    if not file.exists():
        sys.exit(f"{file} was not found.")
    found, wrong = reconcile(file)
    text = report(found, wrong)
    if "--write" in sys.argv:
        (ROOT / "docs/CHECKLIST_RECONCILIATION.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    sys.exit(1 if wrong else 0)
