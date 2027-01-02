"""Evidence rules. Each test gives the checker a confident claim and expects it to be judged on the text alone."""
import kit
import pytest
from kit import check, claim, conversation, document

from enquiry_mail.models import State as S

SOIL = ("Geotechnical investigation report", "Borehole BH-1, depth 15 m. SPT N value at 3.0 m is 12. Safe bearing capacity 18 t/m2. Ground water table at 2.5 m.")


def test_stated_value_with_matching_quote():
    f = check(conversation("Pile dia is 600 mm and depth is 20 m."), claim("piling.diameter_depth", "600 mm dia, 20 m deep", "Pile dia is 600 mm and depth is 20 m"))
    assert f.status == S.VERIFIED and f.verified_by == "code" and f.evidence[0].message_id == "m1"


@pytest.mark.parametrize("value,quote,status", [
    ("800 mm, 20 m", "Pile dia 800 mm, depth 20 m as agreed", S.UNCLEAR),  # invented words
    ("800 mm, 20 m", "P", S.UNCLEAR),  # A6: one letter
    ("800 mm, 20 m", "Pile dia is 600 mm and depth is 20 m", S.UNCLEAR),  # A6: another value
    ("99 piles", "The plot is ready", S.UNCLEAR),  # A6: a real quote about something else
])
def test_quote_must_prove_the_value(value, quote, status):
    f = check(conversation("Pile dia is 600 mm and depth is 20 m. The plot is ready."), claim("piling.diameter_depth", value, quote))
    assert f.status == status and f.note


def test_two_facts_in_two_sentences():
    conv = conversation("Pile diameter: 800 mm\nPile depth: 28 m from GL\nCut off level: (-) 2.0 m")
    c = claim("piling.diameter_depth", "800 mm, 28 m", "Pile diameter: 800 mm")
    c.evidence += claim("x", "", "Pile depth: 28 m from GL").evidence
    assert check(conv, c).status == S.VERIFIED
    c.value = "900 mm, 28 m"
    assert check(conv, c).status == S.UNCLEAR
    assert check(conv, claim("piling.cut_off_level", "-2.0 m", "Cut off level: (-) 2.0 m")).status == S.VERIFIED


def test_real_quote_that_code_cannot_confirm_goes_to_a_person_not_the_customer():
    f = check(conversation("हमें कानपुर में पाइलिंग कार्य के लिए कोटेशन चाहिए।"), claim("piling.location", "Kanpur", "हमें कानपुर में पाइलिंग कार्य"))
    assert f.status == S.UNCLEAR and f.hold_question and "Please check" in f.note


def test_right_value_with_a_wrong_quote_gets_the_real_sentence():
    """The built-in rules find the proof themselves, so the person never sees an invented quote."""
    f = check(conversation("Hello.", "Pile dia is 600 mm and depth is 20 m."), claim("piling.diameter_depth", "600 mm, 20 m", "dia six hundred as agreed"))
    assert f.status == S.VERIFIED and {(e.message_id, e.quote) for e in f.evidence} == {("m2", "Pile dia is 600 mm and depth is 20 m.")}


def test_invented_quote_from_a_file_is_not_found():  # A4
    conv = conversation("See the file.", documents=[document("spec.pdf", "General notes for the contractor.")])
    assert check(conv, claim("piling.safe_load", "120 T", "Safe load 120 T", file="spec.pdf")).status == S.UNCLEAR


def test_quote_must_be_in_the_source_named():
    conv = conversation("Nothing here.", documents=[document("spec.pdf", "Safe load per pile 120 MT.")])
    assert check(conv, claim("piling.safe_load", "120 MT", "Safe load per pile 120 MT", file="spec.pdf")).status == S.VERIFIED
    f = check(conv, claim("piling.safe_load", "120 MT", "Safe load per pile 120 MT"))  # wrongly attributed to the email
    assert f.evidence[0].filename == "spec.pdf" and f.evidence[0].page == 1


def test_page_reference_comes_from_the_text_not_the_ai():
    conv = conversation("See the file.", documents=[document("spec.pdf", "Cover", "Safe load per pile 120 MT.")])
    c = claim("piling.safe_load", "120 MT", "Safe load per pile 120 MT", file="spec.pdf")
    c.evidence[0].page = 9
    assert check(conv, c).evidence[0].page == 2


def test_our_own_words_are_never_evidence():  # A5
    conv = conversation("Please quote for piling.", "@Payment terms are 30 days from bill. Please share the soil report.")
    f = check(conv, claim("piling.payment_terms", "30 days from bill", "Payment terms are 30 days from bill", message_id="m2"))
    assert f.status == S.UNCLEAR and "our own message" in f.note and f.already_asked
    assert check(conv, claim("piling.soil_report", "shared", "share the soil report", message_id="m2")).status == S.MISSING


def test_file_name_is_not_the_document():  # A7
    conv = conversation("Soil report attached.", documents=[document("soil report.pdf", "Minutes of the meeting held on Monday.")])
    f = check(conv, claim("piling.soil_report", "attached", "Soil report attached"))
    assert f.status == S.UNCLEAR and "content does not look like one" in f.note


def test_document_is_found_by_its_content_whatever_its_name():
    f = check(conversation("PFA", documents=[document("scan_004.pdf", *SOIL)]), claim("piling.soil_report", kind="not_stated"))
    assert f.status == S.VERIFIED and f.evidence[0].filename == "scan_004.pdf" and f.evidence[0].page


@pytest.mark.parametrize("status", ["unreadable", "unsupported", "link"])
def test_unread_file_means_pending(status):
    f = check(conversation("PFA", documents=[document("soil report.pdf", status=status)]), claim("piling.soil_report", "yes", "PFA"))
    assert f.status == S.PENDING_DOCUMENT and "soil report.pdf" in f.note


def test_attached_but_not_there():
    f = check(conversation("Please find attached the soil report."), claim("piling.soil_report", "attached", "attached the soil report"))
    assert f.status == S.MISSING and "send it again" in f.question


def test_scan_read_by_the_ai_waits_for_a_person():
    d = document("scan.pdf", status="unreadable")
    d.binary_b64 = "AAAA"
    f = check(conversation("PFA", documents=[d]), claim("piling.safe_load", "120 MT", "Safe load 120 MT", file="scan.pdf"))
    assert f.status == S.PENDING_DOCUMENT and f.value == "120 MT"


@pytest.mark.parametrize("text", ["Payment terms will be shared later.", "Payment terms are not finalised.", "Kindly mention your payment terms.", "What are your payment terms?"])
def test_later_and_questions_are_missing(text):
    f = check(conversation(text), claim("piling.payment_terms", "payment terms", text))
    assert f.status in (S.MISSING, S.UNCLEAR) and f.status != S.VERIFIED


@pytest.mark.parametrize("text", ["Duration will be about 4 months.", "Duration is 4 months, subject to approval.", "Tentative duration: 4 months."])
def test_hedged_values_are_conditional(text):
    f = check(conversation(text), claim("piling.duration", "4 months", text.rstrip(".")))
    assert f.status == S.CONDITIONAL and "final" in f.question


def test_count_is_not_a_negative():
    f = check(conversation("We need 1 no. piling rig at Bharuch.", subject="Rig"), claim("hiring.location", "Bharuch", "1 no. piling rig at Bharuch"))
    assert f.status == S.VERIFIED


def test_two_sources_that_disagree():  # B10
    conv = conversation("Duration is 4 months.", documents=[document("tender.pdf", "Time for completion: 6 months.")])
    f = check(conv, claim("piling.duration", "4 months", "Duration is 4 months"))
    assert f.status == S.CONFLICTING and len(f.evidence) == 2 and "4 months" in f.question and "6 months" in f.question


@pytest.mark.parametrize("name", ["soil report.pdf", "scan_004.pdf"])
def test_borehole_depth_is_not_the_pile_depth(name):
    conv = conversation("Pile dia is 600 mm and depth is 20 m.", documents=[document(name, *SOIL)])
    assert check(conv, claim("piling.diameter_depth", "600 mm, 20 m", "Pile dia is 600 mm and depth is 20 m")).status == S.VERIFIED
    only = conversation("Pile dia is 600 mm.", documents=[document(name, *SOIL)])
    assert check(only, claim("piling.diameter_depth", "600 mm, 15 m", "Borehole BH-1, depth 15 m", file=name)).status == S.UNCLEAR
    assert check(only, claim("piling.water_level", "2.5 m", "Ground water table at 2.5 m", file=name)).status == S.VERIFIED


def test_contradiction_is_seen_even_if_the_ai_says_nothing():
    conv = conversation("Duration is 4 months.", "Time for completion is 6 months.")
    assert check(conv, claim("piling.duration", kind="not_stated")).status == S.CONFLICTING


def test_correction_replaces_the_old_value():
    conv = conversation("Duration is 4 months.", "Please read the duration as 6 months instead of 4 months.")
    assert check(conv, claim("piling.duration", "6 months", "read the duration as 6 months", message_id="m2")).status == S.VERIFIED
    assert check(conv, claim("piling.duration", "4 months", "Duration is 4 months")).status == S.CONFLICTING


@pytest.mark.parametrize("text,value,status", [
    ("Steel will be supplied by us.", "Client", S.VERIFIED), ("Steel will be supplied by us.", "Our scope", S.UNCLEAR),
    ("Steel in your scope.", "Our scope", S.VERIFIED), ("Steel is not in your scope.", "Our scope", S.UNCLEAR), ("Steel grade is Fe 500D.", "Client", S.UNCLEAR),
])
def test_scope_side_must_match(text, value, status):
    assert check(conversation(text), claim("piling.scope_steel", value, text.rstrip("."))).status == status


def test_low_confidence_is_unclear():
    assert check(conversation("Duration is 4 months."), claim("piling.duration", "4 months", "Duration is 4 months", confidence=0.3)).status == S.UNCLEAR


def test_not_processed_is_its_own_state():  # A3
    f = kit.Checker(conversation("x")).check(kit.LISTS.item("piling.boq"), None)
    assert f.status == S.UNPROCESSED


def test_not_applicable_needs_evidence_and_a_person():
    conv = conversation("This is a dry bored pile job with no slurry.")
    assert check(conv, claim("piling.scope_polymer_bentonite", kind="not_applicable")).status == S.UNCLEAR
    f = check(conv, claim("piling.scope_polymer_bentonite", kind="not_applicable", quote="dry bored pile job with no slurry", reason="No slurry"))
    assert f.status == S.NOT_APPLICABLE and f.verified_by == "none"


def test_internal_items_are_never_decided_by_the_ai():
    item = next(i for i in kit.LISTS.items() if i.internal)
    f = check(conversation("x"), claim(item.id, "done", "x"))
    assert f.status == S.NOT_CHECKED and not f.question


def test_an_answer_the_ai_missed_is_shown_not_asked():
    f = check(conversation("Duration is 4 months."), claim("piling.duration", kind="not_stated"))
    assert f.status == S.UNCLEAR and f.hold_question and f.value


def test_quote_over_two_sentences_cannot_borrow_words():
    f = check(conversation("Payment terms to be discussed. Work is 30 days from bill date."), claim("piling.payment_terms", "30 days", "Payment terms to be discussed. Work is 30 days from bill date."))
    assert f.status != S.VERIFIED


def test_signature_is_not_evidence():
    conv = conversation("Please quote.")
    conv.messages[0].signature = "Regards\nRavi\nSite office: Plot 5, Vapi"
    f = check(conv, claim("piling.location", "Vapi", "Plot 5, Vapi"))
    assert f.status == S.UNCLEAR and "signature" in f.note


@pytest.mark.parametrize("item, value, quote", [
    ("piling.start_date", "500 mm", "Work on the 500 mm piles will start on 15 February 2027."),
    ("piling.duration", "25%", "Time for completion is 2 months and 25% is paid in advance."),
    ("piling.duration", "Time for completion of the piling", "Time for completion of the piling work is 2 months."),
    ("piling.cut_off_level", "11.0 m", "Piles are 11.0 m long below cut-off level."),
    ("piling.cut_off_level", "30", "Concrete up to cut-off level is M30."),
    ("hiring.shift", "10 weeks", "The rig is needed for 10 weeks in double shift."),
    ("hiring.hire_period", "1 no.", "We want to hire 1 no. rig for 6 months."),
    ("hiring.hire_period", "We want to hire 1 no. rig", "We want to hire 1 no. rig (SR-75 or similar) for the coming 6 months."),
])
def test_a_real_sentence_with_the_wrong_figure_proves_nothing(item, value, quote):
    """AUDIT D1: the quote was real, so a figure of another kind or for another item was accepted."""
    assert check(conversation(quote), claim(item, value, quote)).status.value not in ("verified", "conditional")


@pytest.mark.parametrize("item, value, quote", [
    ("piling.start_date", "15 February 2027", "Work on the 500 mm piles will start on 15 February 2027."),
    ("piling.duration", "60 days", "Time for completion is 2 months and 25% is paid in advance."),
    ("hiring.shift", "double shift", "The rig is needed for 10 weeks in double shift."),
    ("hiring.hire_period", "6 months", "We want to hire 1 no. rig for 6 months."),
])
def test_the_right_figure_is_still_accepted(item, value, quote):
    assert check(conversation(quote), claim(item, value, quote)).status.value == "verified"


def test_a_value_may_not_say_more_than_its_quote():
    """AUDIT D3: one word in common was enough for items without figures."""
    text = "Your scope is boring, cage lowering and concreting of the piles."
    assert check(conversation(text), claim("piling.scope_of_work", "Bored piles with boring, cage lowering and concreting", text)).status.value == "verified"
    f = check(conversation(text), claim("piling.scope_of_work", "Boring and concreting, payment fully in advance", text))
    assert f.status.value == "unclear"
    assert check(conversation(text), claim("piling.scope_of_work", "No concreting", text)).status.value != "verified"

