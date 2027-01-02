import copy
import json

import kit
import pytest

from enquiry_mail import checklist as C


def raw():
    return json.loads((kit.DATA / "checklist.json").read_text(encoding="utf-8"))


def test_three_lists_with_unique_permanent_ids():
    ids = [i.id for i in kit.LISTS.items()]
    assert [c.id for c in kit.LISTS.checklists] == ["piling", "civil", "hiring"] and len(ids) == len(set(ids)) == 55
    assert all(i.id.split(".")[0] == i.checklist for i in kit.LISTS.items())
    assert kit.LISTS.item("piling.soil_report").document_type == "soil"


def test_removing_an_item_does_not_change_other_ids():  # A9
    r = raw()
    before = [i.id for i in C.parse(raw()).items()]
    gone = r["checklists"][0]["items"].pop(0)["id"]
    assert [i.id for i in C.parse(r).items()] == [i for i in before if i != gone]


def test_notes_refer_to_real_items():
    assert len(kit.LISTS.notes) == len(raw()["notes"])


def test_internal_items_have_no_client_question():
    internal = [i for i in kit.LISTS.items() if i.internal]
    assert internal and all(not i.question for i in internal)
    assert all(i.question for i in kit.LISTS.items() if not i.internal)


@pytest.mark.parametrize("change", [
    lambda r: r["checklists"][0]["items"].append(copy.deepcopy(r["checklists"][0]["items"][0])),
    lambda r: r["checklists"].append(copy.deepcopy(r["checklists"][0])),
    lambda r: r["checklists"][0]["items"][0].update(id="Bad ID"),
    lambda r: r["checklists"][0]["items"][0].update(anchors=["("]),
    lambda r: r.update(checklists=[]), lambda r: r.update(checklists=["piling"]), lambda r: r.update(checklists=7), lambda r: r["checklists"][0]["items"].append("BOQ"),
])
def test_invalid_definitions_are_rejected(change):
    r = raw()
    change(r)
    with pytest.raises(C.ChecklistError):
        C.parse(r)


def test_old_text_format_keeps_permanent_ids():
    text = "# Piling work\n- BOQ\n- Soil report\n- Anchor bolts\n- (Find out) Labour license\n- BOQ\n\n# Scaffolding\n1. Height of scaffold"
    new, notes = C.from_legacy_text(text, kit.LISTS)
    s = C.parse(new)
    ids = [i.id for i in s.items()]
    assert ids[:2] == ["piling.boq", "piling.soil_report"] and "piling.anchor_bolts" in ids and "scaffolding.height_of_scaffold" in ids
    assert s.item(next(i for i in ids if "labour_licen" in i)).internal
    assert any("twice" in n for n in notes)
    with pytest.raises(C.ChecklistError):
        C.from_legacy_text("BOQ without a heading", kit.LISTS)
