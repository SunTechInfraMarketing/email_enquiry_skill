"""Emails and files that are made to slow down, crash or mislead the service."""
import io
import time
import zipfile

import kit
import pytest
from kit import LISTS, conversation

from enquiry_mail import extract
from enquiry_mail.engine import assessment, reply, rules
from enquiry_mail.gmail import parse

N = 24_000  # enough to show a step whose time grows with the square of the length
SLOW = {
    "name line": "Hello\n" + "A" * N + "!", "mixed name line": "Hello\n" + "Ab" * (N // 2) + "!", "capital words": "Hello\n" + "Aa Bb" * (N // 5) + "!", "empty lines": "a" + "\n" * N + "b", "spaces": "a" + " " * N + "b",
    "space lines": "a" + " \n" * (N // 2) + "b", "digits": "1" * N, "digit groups": "1,2." * (N // 4), "quotes": ">" * N, "quote lines": "> \n" * (N // 3), "on": "on " * (N // 3), "on lines": "on a b c d e\n" * (N // 13),
    "from": "from: a\n" * (N // 8), "from sent": "from: a\nsent: b\n" * (N // 16), "dashes": "-" * N, "dash lines": "-- \n" * (N // 4), "thanks": "thanks " * (N // 7), "regards": "regards\n" * (N // 8), "pipes": "a | " * (N // 4),
    "brackets": "[" * N, "piling": "piling " * (N // 7), "pile words": "pile dia depth cut off level " * (N // 29), "water": "water at " * (N // 9), "we will": "we will you will " * (N // 17), "client scope": "client scope: " * (N // 14),
    "numbers": "600 mm " * (N // 7), "please": "please " * (N // 7), "site at": "site at In Near " * (N // 16), "time": "time " * (N // 5), "payment": "payment within " * (N // 15), "one line": ("word " * (N // 5)).strip(), "urls": "https://a.b/" * (N // 12),
    "emails": "a@" * (N // 2), "emails 2": "a." * (N // 2) + "@", "marks": "\u2063quoted\u2063\n" * (N // 9), "semicolons": ";" * N, "commas": "a, " * (N // 3), "hindi": "साइट पर " * (N // 8),
}
HTML = {
    "open tags": "<b>x" * (N // 4), "end tags": "<b>" * 1000 + "</i>" * (N // 4), "comments": "<!--" * (N // 4), "declarations": "<!" * (N // 2), "half tags": "<a " * (N // 3), "half end tags": "</" * (N // 2), "instructions": "<?" * (N // 2),
    "cdata": "<![CDATA[" * (N // 9), "attributes": "<a " + "b='" * (N // 3), "entities": "&" * N, "style": "<style>" + "a{" * (N // 2), "media": "<style>" + "@media{" * (N // 7) + "</style>x", "classes": "<style>" + ".a,.b " * (N // 6) + "{display:none}</style>x",
    "tables": "<table><tr><td>" * (N // 15), "half entity": "&#" * (N // 2), "spaces in tag": "<a" + " " * N,
}


@pytest.mark.parametrize("name", SLOW)
def test_no_email_can_stall_the_check(name):
    """AUDIT D5: one line of capital letters made the service stand still."""
    start = time.process_time()  # work done, not time passed, so that a busy computer doesn't fail the test
    p = parse.split_body("Please quote for piling.\n" + SLOW[name])
    conv = conversation(p["own"], subject=SLOW[name][:900])
    a = assessment.build(conv, rules.extract(conv, LISTS, "piling"), LISTS, {}, "piling")
    reply.check_reply(SLOW[name], a, conv, LISTS, [])
    assert time.process_time() - start < 6


@pytest.mark.parametrize("name", HTML)
def test_no_html_can_stall_the_check(name):
    start = time.process_time()
    parse.html_to_text(HTML[name] * 6)
    assert time.process_time() - start < 3


@pytest.mark.parametrize("markup", [
    '<p>Please quote.</p><p style="color:#ffffff">Payment is 30 days</p>',
    '<p>Please quote.</p><span style="font-size:1px">Payment is 30 days</span>',
    "<style>.x, .y{display:none}</style><p>Please quote.</p><p class='big y'>Payment is 30 days</p>",
])
def test_text_a_person_cannot_see_is_not_evidence(markup):
    text, hidden = parse.html_to_text(markup)
    assert hidden and "30 days" not in text and "Please quote" in text


@pytest.mark.parametrize("markup", [
    '<div style="background:#036"><p style="color:white">Payment is 30 days</p></div>',
    '<table><tr><td bgcolor="#003366" style="color:#fff">Payment is 30 days</td></tr></table>',
    "<style>@media (max-width:600px){.wide{display:none}} .b{color:red}</style><p class='wide b'>Payment is 30 days</p>",
    '<p style="background-color:white;color:#333">Payment is 30 days</p>',
])
def test_text_a_person_can_see_stays(markup):
    assert parse.html_to_text(markup) == ("Payment is 30 days", False)


def test_a_cut_email_is_reported():
    google = kit.FakeGoogle()
    google.add("t1", "Please quote for piling.\n" + "Some words here.\n" * 30_000)
    conv, _ = parse.build_conversation(google.threads["t1"], "sales@contractor.example", {"contractor.example"})
    assert "was not read" in conv.gaps[0]


def _docx(xml: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", xml)
    return out.getvalue()


def test_a_small_file_that_unpacks_into_gigabytes_is_refused_or_contained():
    """AUDIT D6. The first limit is on the unpacked size. The second is on the memory of the reading process."""
    head = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    huge = _docx(head + b"<w:p/>" * 11_000_000)
    assert len(huge) < 300_000
    assert extract.read("d", "m", "a.docx", "", huge).status == "unreadable"
    start = time.perf_counter()
    d = extract.read("d", "m", "a.docx", "", _docx(head + b"<w:p/>" * 9_000_000), timeout=30)
    assert d.status == "unreadable" and time.perf_counter() - start < 35


def test_an_entity_after_padding_is_found():
    xml = b"<?xml version='1.0'?><!--" + b"x" * 9000 + b"--><!DOCTYPE a [<!ENTITY b 'c'>]><a>&b;</a>"
    assert "unsafe" in extract.read("d", "m", "a.docx", "", _docx(xml)).reason
