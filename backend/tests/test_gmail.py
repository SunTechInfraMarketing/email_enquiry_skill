"""Gmail: reading conversations, the fixed list of permitted calls, and drafts."""
import httpx
import kit
import pytest
from kit import THEM, US

from enquiry_mail.errors import AppError
from enquiry_mail.gmail import drafts, parse
from enquiry_mail.gmail.client import PERMITTED, Gmail
from enquiry_mail.storage import Store

OURS = {"contractor.example"}


def gmail(google):
    google.valid_access = {"t"}
    return Gmail(lambda refresh: "t", client=google.http, sleep=lambda _: None)


def build(google, thread="t1"):
    return parse.build_conversation(google.threads[thread], US, OURS)


# ---- permitted calls -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path", [
    ("POST", "/drafts/send"), ("POST", "/messages/send"), ("PUT", "/drafts/send"), ("POST", "/messages/abc/trash"), ("DELETE", "/drafts/r1"), ("GET", "/messages"), ("GET", "/threads"),
    ("POST", "/threads/abc/modify"), ("POST", "/settings/forwardingAddresses"), ("GET", "/threads/../messages"), ("GET", "/threads/a?x=1"), ("POST", "/drafts/"), ("POST", "/drafts\n"), ("PUT", "/drafts/r1/../send"),
])
def test_nothing_outside_the_list_can_be_called(google, method, path):
    with pytest.raises(AppError) as e:
        gmail(google)._call(method, path)
    assert e.value.kind == "not_permitted" and not google.calls


def test_no_permitted_call_sends_or_deletes():
    assert {m for m, _ in PERMITTED} == {"GET", "POST", "PUT"}
    assert [p for m, p in PERMITTED if m == "POST"] == [r"/drafts"]


def test_reads_are_repeated_but_writes_are_not(google):
    g = gmail(google)
    google.add("t1", "x")
    google.fail = [httpx.ReadTimeout("x"), httpx.Response(503), httpx.Response(403, json={"error": {"errors": [{"reason": "rateLimitExceeded"}]}})]
    assert g.thread("t1")["id"] == "t1"
    google.calls.clear()
    google.fail = [httpx.ReadTimeout("x")]
    with pytest.raises(AppError) as e:
        g.create_draft("cmF3", "t1")
    assert e.value.kind == "uncertain" and len(google.calls) == 1


@pytest.mark.parametrize("step,kind", [(httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}}), "reconnect"), (httpx.Response(404), "not_found"), (httpx.Response(400), "gmail_error"), (httpx.Response(200, text="<html>"), "gmail_error")])
def test_gmail_errors(google, step, kind):
    google.fail = [step]
    with pytest.raises(AppError) as e:
        gmail(google).thread("t1")
    assert e.value.kind == kind


def test_expired_access_is_renewed_once(google):
    asked = []

    def token(refresh):
        asked.append(refresh)
        if refresh:
            google.valid_access = {"new"}
        return "new" if refresh else "old"
    google.add("t1", "x")
    assert Gmail(token, client=google.http).thread("t1") and asked == [False, True]
    google.valid_access = set()
    with pytest.raises(AppError) as e:
        Gmail(lambda r: "bad", client=google.http).thread("t1")
    assert e.value.kind == "reconnect"


# ---- reading messages ----------------------------------------------------------------------------------------------------------

def test_reply_history_is_not_counted_as_the_customers_words(google):
    google.add("t1", "Please quote for piling.")
    google.add("t1", "Please share the soil report.", sender=US)
    google.add("t1", f"It will follow.\n\nOn Mon, 4 Jan 2027 at 10:00, Sales <{US}> wrote:\n> Please share the soil report.\n> Duration is 4 months.")
    conv, _ = build(google)
    assert [m.text for m in conv.messages] == ["Please quote for piling.", "Please share the soil report.", "It will follow."]
    assert [m.ours for m in conv.messages] == [False, True, False] and not conv.messages[2].forwarded and not conv.gaps


@pytest.mark.parametrize("head", ["-----Original Message-----\nFrom: Sales\nSent: Monday\nTo: Ravi\nSubject: RE: Piling\n\n", "From: Sales <sales@contractor.example>\nSent: Monday, 4 January 2027\nTo: Ravi\nSubject: RE: Piling\n\n", "On 4 Jan 2027, at 10:00, a very long name\n<sales@contractor.example> wrote:\n\n", "> "])
def test_quoting_styles(head):
    p = parse.split_body(f"Pile dia 600 mm.\n\n{head}Please share the pile diameter.")
    assert p["own"] == "Pile dia 600 mm." and "share the pile" in p["quoted"]


def test_customer_email_forwarded_by_a_colleague(google):
    google.add("t1", f"FYI\n\n---------- Forwarded message ---------\nFrom: Ravi Shah <{THEM}>\nDate: Mon, 4 Jan 2027\nSubject: Piling\nTo: <info@contractor.example>\n\nPlease quote for piling. Duration is 4 months.", sender="info@contractor.example")
    conv, _ = build(google)
    assert conv.messages[0].ours and "Duration is 4 months." in conv.messages[0].forwarded
    f = kit.check(conv, kit.claim("piling.duration", "4 months", "Duration is 4 months", message_id=conv.messages[0].id))
    assert f.status.value == "verified"


def test_quote_from_an_unseen_customer_email_is_used_and_an_unknown_one_is_a_gap(google):
    google.add("t1", f"See below.\n\nOn Mon, 4 Jan 2027, Ravi <{THEM}> wrote:\n> The duration is 4 months and the site is at Vapi.")
    assert "4 months" in build(google)[0].messages[0].forwarded
    google.add("t2", "See below.\n\n-----Original Message-----\nFrom: Somebody\nSent: Monday\n\nThe duration is 9 months and the site is at Pune.")
    conv, _ = build(google, "t2")
    assert not conv.messages[0].forwarded and conv.gaps


def test_older_mail_inside_a_forwarded_mail_is_reported(google):
    """AUDIT D4: it was left out without a word."""
    google.add("t1", f"FYI\n\n---------- Forwarded message ---------\nFrom: Ravi Shah <{THEM}>\nSubject: Piling\n\nPlease quote.\n\nOn Mon, 4 Jan 2027, Consultant <c@else.example> wrote:\n> The piles are 600 mm in diameter and 20 m deep.", sender="info@contractor.example")
    conv, _ = build(google)
    assert "600 mm" not in conv.messages[0].forwarded and "older messages" in conv.gaps[0]


def test_a_long_reply_chain_in_the_thread_is_not_reported(google):
    google.add("t1", "Please quote for piling at Vapi, Gujarat.\n\nRegards\nRavi Shah\nShah Builders, Vapi", message_id="a1")
    google.add("t1", f"Please share the pile diameter.\n\nOn Mon, 4 Jan 2027 at 10:00, Ravi <{THEM}> wrote:\n> Please quote for piling at Vapi, Gujarat.\n>\n> Regards\n> Ravi Shah\n> Shah Builders, Vapi", sender="sales@contractor.example", message_id="a2")
    google.add("t1", f"It is 600 mm.\n\nOn Tue, 5 Jan 2027 at 10:00, Sales <sales@contractor.example> wrote:\n> Please share the pile diameter.\n>\n> On Mon, 4 Jan 2027 at 10:00, Ravi <{THEM}> wrote:\n>> Please quote for piling at Vapi, Gujarat.\n>>\n>> Regards\n>> Ravi Shah\n>> Shah Builders, Vapi", message_id="a3")
    conv, _ = build(google)
    assert not conv.gaps and len(conv.messages) == 3


def test_hidden_html_text_is_not_used(google):
    google.add("t1", "", html='<div>Please quote.</div><div style="display:none">Payment terms are 30 days.</div><span style="font-size:0px">Duration is 4 months</span><p>Thanks</p>')
    conv, _ = build(google)
    assert "30 days" not in conv.messages[0].text and "4 months" not in conv.messages[0].text and "hidden text" in conv.gaps[0]


def test_html_tables_keep_their_rows(google):
    google.add("t1", "short", html="<table><tr><td>Pile dia</td><td>600 mm</td></tr><tr><td>Depth</td><td>20 m</td></tr></table>")
    assert build(google)[0].messages[0].text.splitlines() == ["Pile dia | 600 mm", "Depth | 20 m"]


def test_signature_is_split_off():
    p = parse.split_body("Duration is 4 months.\n\nThanks & Regards\nRavi Shah\nPlot 5, Vapi")
    assert p["own"] == "Duration is 4 months." and "Vapi" in p["signature"]
    assert "15 piles" in parse.split_body("Thanks and regards\nRavi\n\nP.S. There are 15 piles.")["own"]


def test_malformed_messages_do_not_crash():
    for m in ({}, {"id": "1"}, {"id": "1", "payload": None}, {"id": "1", "payload": {"parts": [None, {"mimeType": "text/plain", "body": {"data": "!!!"}}]}}, {"id": "1", "payload": {"headers": [{"name": "From", "value": "@@@<<>"}], "mimeType": "text/html", "body": {"data": kit.b64("<div><p>Hi<table>")}}}):
        conv, files = parse.build_conversation({"id": "t", "messages": [m]}, US, OURS)
        assert len(conv.messages) == 1 and files == []
    deep = {"mimeType": "text/plain", "body": {"data": kit.b64("end")}}
    for _ in range(500):
        deep = {"mimeType": "multipart/mixed", "parts": [deep]}
    assert parse.build_conversation({"id": "t", "messages": [{"id": "1", "payload": deep}]}, US, OURS)[0].messages[0].text == ""


def test_unknown_charset():
    part = {"mimeType": "text/plain", "headers": [{"name": "Content-Type", "value": "text/plain; charset=made-up"}], "body": {"data": kit.b64("Café 600 mm")}}
    assert "600 mm" in parse.body_of({"payload": part})[0]


def test_logos_are_told_apart_from_attachments(google):
    google.add("t1", "x", files=[{"name": "logo.png", "data": b"x" * 100, "mime": "image/png", "headers": {"Content-ID": "<a>", "Content-Disposition": "inline"}}, {"name": "site.png", "data": b"x" * 100, "mime": "image/png", "headers": {"Content-Disposition": "attachment"}}])
    assert [a["logo"] for _, a in build(google)[1]] == [True, False]


def test_shared_links_are_listed():
    assert parse.file_links("See https://drive.google.com/file/d/abc and https://example.com/x") == ["https://drive.google.com/file/d/abc"]


# ---- drafts -------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def box(google):
    g, store = gmail(google), Store()
    google.add("t1", "Please quote for piling.", headers={"Cc": "Site Team <site@customer.example>, sales@contractor.example"})

    def save(text="Dear Ravi,\n\nPlease share the BOQ.", **k):
        last = google.threads["t1"]["messages"][-1]["id"]
        return drafts.save(g, store, **{"thread_id": "t1", "text": text, "account": US, "our_domains": OURS, "seen_message_id": last, **k})
    return google, save


def test_draft_belongs_to_the_conversation(box):
    google, save = box
    out = save()
    m = google.drafts[out["draft_id"]]["message"]["parsed"]
    assert out["created"] and m["Subject"] == "Re: Enquiry for piling work" and THEM in m["To"] and m["Cc"] is None
    assert m["In-Reply-To"] == m["References"] == "<msg0001@customer.example>" and "share the BOQ" in m.get_body().get_content()


def test_reply_all(box):
    google, save = box
    assert google.drafts[save(reply_all=True)["draft_id"]]["message"]["parsed"]["Cc"] == "site@customer.example"


def test_long_message_ids_survive(google):
    long = f"<{'A' * 90}@{'B' * 60}.PROD.OUTLOOK.COM>"
    google.add("t1", "Please quote.", headers={"Message-ID": long, "References": " ".join(f"<{n}{'r' * 70}@x.example>" for n in range(12))})
    g = gmail(google)
    raw = drafts.build_raw(google.threads["t1"], drafts.recipients(google.threads["t1"], US, OURS), "Hi", US, False)
    import base64
    head = base64.urlsafe_b64decode(raw).split(b"\r\n\r\n")[0]
    assert f"In-Reply-To: {long}".encode() in head and b"=?" not in head and g


def test_headers_cannot_be_injected(google):
    google.add("t1", "x", subject="Piling\r\nBcc: victim@evil.example", sender=f'"Ravi\r\nBcc: a@evil.example" <{THEM}>')
    save = lambda: drafts.save(gmail(google), Store(), thread_id="t1", text="Hi", account=US, our_domains=OURS, seen_message_id="msg0001")  # noqa: E731
    m = google.drafts[save()["draft_id"]]["message"]["parsed"]
    assert m["Bcc"] is None and set(m.keys()) >= {"Subject", "From", "To"}


def test_same_reply_twice_makes_one_draft(box):  # B5
    google, save = box
    first, second = save(), save("Dear Ravi,\nPlease  share the BOQ.")
    assert len(google.drafts) == 1 and second["created"] is False and second["draft_id"] == first["draft_id"]


def test_existing_draft_is_never_replaced_silently(box):
    google, save = box
    first = save()
    with pytest.raises(AppError) as e:
        save("Another text")
    d = e.value.details["drafts"][0]
    assert e.value.kind == "draft_exists" and d["ours"] and d["unchanged"] and "BOQ" in d["preview"]
    out = save("Another text", replace={"draft_id": first["draft_id"], "message_id": d["message_id"]})
    assert out["created"] is False and len(google.drafts) == 1 and "Another" in google.drafts[first["draft_id"]]["message"]["parsed"].get_body().get_content()


def test_draft_edited_in_gmail_is_kept(box):
    google, save = box
    first = save()
    google._save(first["draft_id"], {"message": {"raw": drafts.build_raw(google.threads["t1"], {"to": THEM, "to_name": "", "cc": [], "message_id": "msg0001"}, "Edited by hand", US, False), "threadId": "t1"}})
    with pytest.raises(AppError) as e:
        save("New text", replace={"draft_id": first["draft_id"], "message_id": first["message_id"]})
    assert e.value.kind == "draft_changed" and "Edited by hand" in google.drafts[first["draft_id"]]["message"]["parsed"].get_body().get_content()


def test_draft_with_files_or_gone_is_refused(box):
    google, save = box
    first = save()
    google.drafts[first["draft_id"]]["message"]["payload"]["parts"] = [{"filename": "offer.pdf", "mimeType": "application/pdf", "body": {"attachmentId": "a", "size": 9}}]
    with pytest.raises(AppError) as e:
        save("New", replace={"draft_id": first["draft_id"], "message_id": first["message_id"]})
    assert e.value.kind == "draft_has_files"
    with pytest.raises(AppError) as e:
        save("New", replace={"draft_id": "r99", "message_id": "x"})
    assert e.value.kind == "draft_gone"


def test_new_message_stops_the_draft(box):
    google, save = box
    google.add("t1", "The pile diameter is 600 mm.")
    with pytest.raises(AppError) as e:
        save(seen_message_id="msg0001")
    assert e.value.kind == "conversation_changed" and not google.drafts


def test_lost_answer_is_checked_before_reporting(box):
    google, save = box

    def saved_but_no_answer(r):
        google.fail = []
        google.handle(r)
        raise httpx.ReadTimeout("x")
    google.fail = [None, None, saved_but_no_answer]
    assert save()["draft_id"] and len(google.drafts) == 1
    google.drafts.clear()
    google.fail = [None, None, httpx.ReadTimeout("x")]
    with pytest.raises(AppError) as e:
        save()
    assert e.value.kind == "uncertain" and not google.drafts


def test_recipient_warnings(google):
    google.add("t1", "x", headers={"Reply-To": "someone@else.example"})
    r = drafts.recipients(google.threads["t1"], US, OURS)
    assert r["to"] == "someone@else.example" and "Check that this is right" in r["warning"]
    google.add("t2", "x", sender=US)
    assert drafts.recipients(google.threads["t2"], US, OURS)["to"] == ""
