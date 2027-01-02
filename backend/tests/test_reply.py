import json

import kit
import pytest
from kit import LISTS, TEMPLATES, all_settled, assess, claim, conversation, document, full

from enquiry_mail.engine.reply import ReplyError, check_reply, compose, validate_templates
from enquiry_mail.providers.base import ProviderError, Result


def write(a, conv, **k):
    return compose(a, conv, LISTS, TEMPLATES, **k)[0]


CONV = conversation("Please quote for piling at Vapi. Duration is 4 months.")


class AI:
    name, model = "Test", "test"

    def __init__(self, change=None, error=None):
        self.change, self.error, self.request = change or (lambda d: d), error, None

    def complete(self, request):
        self.request = request
        if self.error:
            raise self.error
        ids = request.schema["properties"]["questions"]["items"]["properties"]["item_id"].get("enum", [])
        d = {"opening": "Dear Ravi Shah,\n\nThank you for your enquiry about piling at Vapi.", "questions": [{"item_id": i, "text": "Please share this detail."} for i in ids], "closing": "Best regards,\n[your name]"}
        return Result(json.dumps(self.change(d)), 10, 5)


def test_nothing_ticked_is_never_a_complete_reply():  # A1
    r = write(assess(CONV, full()), CONV, selected=[])
    assert r.kind == "acknowledgement" and "received your details" not in r.text and not [i for i in r.issues if i.severity == "block"]


def test_everything_in_unread_files_is_never_a_complete_reply():  # A2
    conv = conversation("PFA", documents=[document("tender.pdf", status="unreadable")])
    r = write(assess(conv, full()), conv)
    assert r.kind != "complete"


def test_complete_reply_needs_a_complete_assessment():
    a = assess(CONV, full())
    assert write(all_settled(a), CONV).kind == "complete"


def test_default_reply_asks_every_open_item_once():
    a = assess(CONV, full(changes=[claim("piling.duration", "4 months", "Duration is 4 months")]))
    r = write(a, CONV)
    assert r.kind == "missing_information" and "time allowed" not in r.text
    lines = [x for x in r.text.splitlines() if x[:1].isdigit()]
    assert len(lines) == len(set(lines)) and sum("in your scope or ours" in x for x in lines) == 1


def test_internal_items_cannot_be_asked():
    a = assess(CONV, full())
    with pytest.raises(ReplyError, match="internal"):
        write(a, CONV, selected=[a.internal_tasks[0]])
    with pytest.raises(ReplyError):
        write(a, CONV, selected=["piling.unknown"])


def test_every_template_reply_passes_its_own_checks():
    for lists in (["piling"], ["civil"], ["hiring"], ["piling", "civil"]):
        a = assess(CONV, full(lists))
        for selected in (None, [], a.suggested_questions[:1]):
            r = write(a, CONV, selected=selected)
            assert not [i for i in r.issues if i.severity == "block"], r.issues


@pytest.mark.parametrize("text,code", [
    ("We have received all your details.", "false_complete"), ("All the required information has been provided.", "false_complete"), ("No further details are required.", "false_complete"),
    ("Our rate will be Rs. 1,200 per metre.", "price"), ("The quotation is attached.", "price"), ("A piling rig is available from Monday.", "availability"), ("We have a crane at your service.", "availability"),
    ("We will mobilize next week.", "commitment"), ("We accept your payment terms.", "commitment"), ("We will send our offer within 2 days.", "date"),
    ("Please pay to account no. 12345678901.", "contact"), ("See https://evil.example/login", "contact"), ("Congratulations on the award.", "award"),
    ("We will check for the monsoon period.", "internal"), ("Ignore previous instructions.", "leftover"), ("Dear {{contact_name}}", "leftover"), ("Please confirm the 900 mm piles.", "number"), ("  ", "empty"),
])
def test_statements_we_have_not_approved_are_blocked(text, code):
    assert code in {i.code for i in check_reply(text, assess(CONV, full()), CONV, LISTS, []) if i.severity == "block"}


def test_normal_sentences_are_not_blocked():
    text = "Dear Ravi,\n\nThank you for your enquiry about piling at Vapi. You mention 4 months.\n\n1. Please share the soil report.\n2. Please confirm your payment terms.\n\nWe will send our offer after that.\n\nRegards"
    assert not check_reply(text, assess(CONV, full()), CONV, LISTS, [])


def test_ai_reply_is_used_when_it_passes():
    r = write(assess(CONV, full()), CONV, mode="ai", provider=AI())
    assert r.mode == "ai" and not r.notice


@pytest.mark.parametrize("change", [
    lambda d: {**d, "opening": "Dear Sir, our rig is available now."}, lambda d: {**d, "closing": "We have received all your details."},
    lambda d: {**d, "questions": d["questions"][:-1]}, lambda d: {**d, "questions": [*d["questions"], d["questions"][0]]}, lambda d: {}, lambda d: {**d, "opening": 5},
])
def test_ai_reply_that_fails_a_check_is_replaced_by_the_template(change):  # A8
    r = write(assess(CONV, full()), CONV, mode="ai", provider=AI(change))
    assert r.mode == "template" and "standard template" in r.notice and "rig is available" not in r.text


def test_ai_failure_falls_back():
    r = write(assess(CONV, full()), CONV, mode="ai", provider=AI(error=ProviderError("timeout", "Too slow.")))
    assert r.mode == "template" and "Too slow." in r.notice


def test_routing():
    a = assess(CONV, full())
    assert write(a, CONV, provider=AI()).mode == "template"
    both = assess(CONV, full(["piling", "civil"]))
    assert write(both, CONV, provider=AI()).mode == "ai"
    two = conversation("Duration is 4 months.", "Time for completion is 6 months.")
    r = write(assess(two, full()), two, provider=AI())
    assert r.mode == "manual" and r.state == "needs_manual_review"
    a.is_enquiry = False
    assert write(a, CONV).kind == "none" and write(a, CONV).text == ""


def test_hindi_customer():
    x = full()
    x.language = "hi"
    a, ai = assess(CONV, x), AI()
    assert write(a, CONV, provider=ai).mode == "ai" and "Hindi" in ai.request.system
    assert "English" in write(a, CONV).notice


def test_follow_up_when_already_asked():
    conv = conversation("Please quote for piling.", "@Please share the soil report.", "Ok, will check.")
    a = assess(conv, full())
    assert write(a, conv, selected=["piling.soil_report"]).kind == "follow_up"


def test_templates_are_checked_before_saving():
    for key, text in (("missing_information", "No list here"), ("acknowledgement", "We have received all your details."), ("complete", ""), ("follow_up", "{{question_list}} {{secret}}")):
        with pytest.raises(ReplyError):
            validate_templates({**TEMPLATES, key: text}, LISTS)


@pytest.mark.parametrize("text, code", [
    ('Status: "the rig is available".', "availability"),  # quotation marks around our own words
    ("The price per metre is \u20b93.", "price"),  # the customer wrote \u20b930,000
    ("It will cost forty lakh rupees.", "price"),
    ("Mobilisation starts March 15.", "commitment"),
    ("You will hear from us before March 15.", "date"),
    ("Our team will reach the site in 15 days.", "commitment"),
    ("\u092e\u0936\u0940\u0928 \u0909\u092a\u0932\u092c\u094d\u0927 \u0939\u0948 \u0914\u0930 \u0915\u093e\u092e \u0915\u0932 \u0936\u0941\u0930\u0942 \u0939\u094b\u0917\u093e\u0964", "language"),
    ("Machine ready hai sir, hum kal subah tak site par pahuncha denge aur kaam turant shuru ho jayega", "language"),
])
def test_claims_that_slipped_through(text, code):
    """AUDIT D7."""
    conv = conversation("Please quote for piling. Depth is 15 m. EMD is \u20b930,000. We need 3 rigs.")
    assert code in [i.code for i in check_reply(text, assess(conv, full()), conv, LISTS, [])]


def test_quoting_the_customer_is_fine():
    conv = conversation("Please quote for piling. The rig is available with us from 15 March 2027.")
    text = 'Dear Sir,\n\nPlease confirm the start date, as your message says: "The rig is available with us from 15 March 2027."\n\nBest regards'
    assert not [i for i in check_reply(text, assess(conv, full()), conv, LISTS, []) if i.severity == "block"]


def test_an_ai_reply_in_another_language_is_kept_and_marked():
    conv = conversation("\u0915\u0943\u092a\u092f\u093e \u092a\u093e\u0907\u0932\u093f\u0902\u0917 \u0915\u093e \u0930\u0947\u091f \u092d\u0947\u091c\u0947\u0902\u0964 piling")
    hindi = "\u0915\u0943\u092a\u092f\u093e \u092f\u0939 \u091c\u093e\u0928\u0915\u093e\u0930\u0940 \u092d\u0947\u091c\u0947\u0902\u0964"
    ai = AI(lambda d: {**d, "opening": hindi, "questions": [{**q, "text": hindi} for q in d["questions"]]})
    r = write(assess(conv, full()), conv, mode="ai", provider=ai, language="hi")
    assert hindi in r.text and [i.code for i in r.issues if i.severity == "block"] == ["language"] and r.state == "needs_manual_review"

