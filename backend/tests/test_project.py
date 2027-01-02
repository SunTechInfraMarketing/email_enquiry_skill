"""Checks on the whole project: one definition of the rules, and a measured limit on wrong findings."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def run(*command):
    return subprocess.run([sys.executable, "-X", "utf8", *map(str, command)], capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120)


def test_extension_and_skill_are_built_from_the_one_definition():
    """AUDIT B11: the skill, the extension and the prompts each had their own list."""
    r = run("tools/build.py", "--check")
    assert r.returncode == 0, r.stdout + r.stderr


def test_an_ai_that_lies_gets_nothing_marked_as_found():
    r = run("evaluation/run.py", "--simulate-bad-ai")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("name", ["handwritten", "generated", "unseen"])
def test_the_built_in_rules_find_nothing_that_is_not_there(name):
    r = run("evaluation/run.py", "--set", name, "--details")
    assert r.returncode == 0, r.stdout + r.stderr


def test_there_are_at_least_100_scenarios_and_their_answers_use_real_items():
    sets = {p.stem: json.loads(p.read_text(encoding="utf-8"))["scenarios"] for p in (ROOT / "evaluation").glob("*.json")}
    known = {i["id"] for c in json.loads((ROOT / "data/checklist.json").read_text(encoding="utf-8"))["checklists"] for i in c["items"]}
    assert sum(map(len, sets.values())) >= 100
    assert not {k for s in sets.values() for x in s for k in x["gold"].get("items", {})} - known


def test_no_secret_and_no_send_function_in_the_source():
    import re
    secret = re.compile(r"AIza[0-9A-Za-z_-]{35}|sk-ant-[0-9A-Za-z_-]{20,}|GOCSPX-[0-9A-Za-z_-]{20,}|ya29\.[0-9A-Za-z_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY")
    skip = {"node_modules", "__pycache__", ".git", ".venv", ".pytest_cache"}
    for p in ROOT.rglob("*"):
        if p.is_file() and not skip & set(p.parts) and p.suffix in {".py", ".js", ".mjs", ".json", ".html", ".md", ".cmd", ".toml", ".css"}:
            text = p.read_text(encoding="utf-8")
            assert not secret.search(text), p
            if p.suffix in {".py", ".js"} and "tests" not in p.parts:
                assert not re.search(r"(?:drafts|messages)/send|gmail\.send\b", text), p


@pytest.fixture
def workbook(tmp_path):
    """A workbook with exactly the cells of the original "Email Check List.xlsx"."""
    from openpyxl import Workbook
    sys.path.insert(0, str(ROOT / "tools"))

    def make(**changes):
        book = Workbook()
        for cell, text in (json.loads((ROOT / "backend/tests/workbook_cells.json").read_text(encoding="utf-8"))["cells"] | changes).items():
            book.active[cell] = text
        book.save(tmp_path / "list.xlsx")
        return tmp_path / "list.xlsx"
    return make


def test_every_workbook_item_is_on_our_checklists_exactly_as_written(workbook):
    from compare_workbook import reconcile, report
    rows, problems = reconcile(workbook())
    assert problems == []
    assert {s: sum(r["section"] == s for r in rows) for s in ("piling", "civil", "hiring")} == {"piling": 27, "civil": 16, "hiring": 13}
    assert [(r["cell"], r["id"]) for r in rows if r["status"] == "Duplicate"] == [("B37", "civil.duration")]
    # "Find out" is for our team. The only customer-column item that is not asked is about our own machines.
    assert {r["id"] for r in rows if (r["column"] == "Find out") != (r["use"] == "Internal check")} == {"hiring.machine_availability"}
    assert (ROOT / "docs/CHECKLIST_RECONCILIATION.md").read_text(encoding="utf-8") == report(rows, problems)


def test_a_changed_new_or_removed_workbook_item_is_reported(workbook):
    from compare_workbook import reconcile
    _, problems = reconcile(workbook(B34="Tender fee", B63="Crane mats", B20=None))
    assert len(problems) == 4 and [p for p in problems if "Tender fee" in p] and [p for p in problems if "Crane mats" in p]
    assert [p for p in problems if p.startswith("civil.emd")] and [p for p in problems if p.startswith("piling.scope_steel")]

