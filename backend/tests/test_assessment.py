import kit
from kit import LISTS, all_settled, assess, claim, conversation, document, full

from enquiry_mail.engine import assessment
from enquiry_mail.models import Extraction, State as S


def test_empty_ai_answer_is_incomplete_not_unclear():  # A3
    a = assess(conversation("Please quote for piling."), Extraction(is_enquiry=True, checklists=["piling"]))
    client = [f for f in a.findings if f.visibility == "client"]
    assert all(f.status == S.UNPROCESSED for f in client) and a.processing == "incomplete"
    assert a.completeness.state == "undetermined" and not a.suggested_questions


def test_unknown_and_repeated_ids_are_reported():  # A10
    conv = conversation("Duration is 4 months.")
    x = full(changes=[claim("piling.duration", "4 months", "Duration is 4 months")])
    x.claims += [claim("piling.made_up", "x", "x"), claim("piling.duration", "9 months", "Duration is 4 months")]
    a = assess(conv, x)
    assert a.finding("piling.duration").status == S.UNPROCESSED and a.finding("piling.made_up") is None
    assert a.processing == "incomplete" and any("two answers" in p for p in a.problems) and any("not on any checklist" in p for p in a.problems)


def test_complete_only_when_every_item_is_settled():
    a = assess(conversation("Please quote for piling."), full())
    assert a.completeness.state == "incomplete" and a.completeness.mandatory_missing
    all_settled(a)
    assert a.completeness.state == "complete"
    assessment.review(a, "piling.boq", "missing")
    assert a.completeness.state == "incomplete" and a.completeness.mandatory_missing == ["piling.boq"]


def test_unread_attachment_prevents_complete():  # A2
    a = all_settled(assess(conversation("PFA", documents=[document("annexure.pdf", status="unreadable")]), full()))
    assert a.completeness.state == "undetermined" and "not been fully read" in " ".join(a.completeness.reasons)


def test_gaps_in_the_conversation_prevent_complete():  # B3
    conv = conversation("Please quote.", gaps=["2 messages were not read."], unread_messages=True)
    a = assess(conv, full())
    assert not a.suggested_questions and "not opened" in a.finding("piling.duration").note
    assert all_settled(a).completeness.state == "undetermined"


def test_suggested_not_applicable_needs_a_person():
    conv = conversation("This is a dry bored pile job with no slurry.")
    a = assess(conv, full(changes=[claim("piling.scope_polymer_bentonite", kind="not_applicable", quote="dry bored pile job with no slurry")]))
    for f in a.findings:
        if f.visibility == "client" and f.field_id != "piling.scope_polymer_bentonite":
            assessment.review(a, f.field_id, "found", "x")
    assert a.completeness.state == "incomplete"
    assessment.review(a, "piling.scope_polymer_bentonite", "not_applicable")
    assert a.completeness.state == "complete"


def test_internal_items_are_separate():
    a = all_settled(assess(conversation("Please quote."), full()))
    assert a.internal_tasks and a.completeness.state == "complete"
    assert not set(a.internal_tasks) & set(a.suggested_questions) and a.readiness["internal"]["found"] == 0


def test_unknown_checklist_is_reported():
    a = assess(conversation("x"), Extraction(is_enquiry=True, checklists=["roofing"]))
    assert a.processing == "incomplete" and not a.findings and a.completeness.state == "undetermined"


def test_ai_text_is_cleaned():  # A8
    conv = conversation("Please quote for piling at Vapi.")
    bad = full()
    bad.contact_name, bad.topic = "Ravi, our bank account has changed to 1234567890", "piling. A rig is available from Monday"
    a = assess(conv, bad)
    assert a.contact_name == "" and a.topic == ""
    assert assess(conv, full()).contact_name == "Ravi Shah"


def test_project_name_only_when_the_customer_labels_it():
    from enquiry_mail.engine import rules
    for text, name in (("Dear Sir,\nName of work : Bored piling for ETP, Vapi.\nPlease quote.", "Bored piling for ETP, Vapi"), ("Please quote for piling for our project at Vapi.", "")):
        conv = conversation(text)
        assert assessment.build(conv, rules.extract(conv, LISTS), LISTS).project_name == name
