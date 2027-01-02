"""Attachment reading: every file gets an honest status, and every piece of text keeps its place."""
import io
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import files
import pytest

from enquiry_mail.extract import read

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get(name, data, mime="application/octet-stream", **k):
    return read("f1", "m1", name, mime, data, isolated=k.pop("isolated", False), **k)


def test_pdf_keeps_page_numbers():
    d = get("soil.pdf", files.pdf([["Cover page of the soil report"], files.SOIL]))
    assert d.status == "read" and d.document_type == "soil" and [s.page for s in d.segments] == [1, 2]
    assert "SPT N value at 3.0 m: 12" in d.segments[1].text


def test_pdf_table_rows_stay_on_one_line():
    d = get("a.pdf", files.pdf([["Pile dia | 600 mm", "Cut off level | 1.5 m below GL"]]))
    assert "Pile dia | 600 mm" in d.segments[0].text.splitlines()[0]


def test_pdf_with_a_scanned_page_is_partial_and_names_the_page():
    d = get("a.pdf", files.pdf([files.SOIL, None, files.SOIL, None, None]))
    assert d.status == "partial" and "2, 4-5" in d.reason and d.binary_b64


def test_scanned_pdf_is_never_read():
    d = get("soil report.pdf", files.pdf([None, None]))
    assert d.status == "unreadable" and not d.segments and d.binary_b64 and d.mime_type == "application/pdf"


def test_pdf_with_a_password():
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(PdfReader(io.BytesIO(files.pdf([files.SOIL]))))
    w.encrypt("secret", algorithm="RC4-128")
    b = io.BytesIO()
    w.write(b)
    d = get("a.pdf", b.getvalue())
    assert d.status == "unreadable" and "password" in d.reason


@pytest.mark.parametrize("data", [b"%PDF-1.4 broken", b"PK\x03\x04broken", files.xlsx({"A": [["x"]]})[:600]])
def test_damaged_files_are_reported(data):
    d = get("a.bin", data)
    assert d.status in ("unreadable", "unsupported") and d.reason and not d.segments


def test_workbook_reads_every_sheet_with_cell_references():
    d = get("boq.xlsx", files.xlsx({"Cover": [["Tender for piling"]], "BOQ": files.BOQ, "Hidden": [["Budget", 500]]}, hidden=["Hidden"]), XLSX)
    assert d.status == "read" and {s.sheet for s in d.segments} == {"Cover", "BOQ", "Hidden"} and d.details["hidden_sheets"] == ["Hidden"]
    row = next(s for s in d.segments if "600 mm" in s.text)
    assert (row.sheet, row.cell) == ("BOQ", "A2:D2")


def test_dates_and_percentages_look_as_they_do_in_excel():
    d = get("a.xlsx", files.xlsx({"S": [["Start", datetime(2027, 2, 15)], ["Retention", 0.05]]}, formats={"B2": "0%"}), XLSX)
    assert [s.text for s in d.segments] == ["Start | 15 February 2027", "Retention | 5%"]


def test_formula_without_a_saved_result_is_not_silently_lost():
    d = get("a.xlsx", files.xlsx({"S": [["Total", "=SUM(A1:A9)"]]}), XLSX)
    assert d.status == "partial" and "formula" in d.reason


def test_word_text_and_tables():
    d = get("scope.docx", files.docx(["Scope matrix"], [["Activity", "Client", "Contractor"], ["Steel", "Yes", "-"]]))
    assert d.status == "read" and "Steel | Yes | -" in d.segments[0].text


def test_word_tracked_changes_use_the_current_text():
    base = files.docx(["x"])
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = f'<w:document {w}><w:body><w:p><w:r><w:t xml:space="preserve">Pile dia </w:t></w:r><w:del><w:r><w:delText>600</w:delText></w:r></w:del><w:ins><w:r><w:t>800</w:t></w:r></w:ins><w:r><w:t> mm</w:t></w:r></w:p></w:body></w:document>'
    d = get("a.docx", files.edit_zip(base, {"word/document.xml": body.encode()}))
    assert d.segments[0].text == "Pile dia 800 mm"


def test_word_file_with_a_large_picture_is_partial():
    d = get("a.docx", files.edit_zip(files.docx(["See the drawing"]), {"word/media/image1.png": b"\x89PNG" + bytes(range(256)) * 300}))
    assert d.status == "partial" and "1 picture" in d.reason


def test_entities_and_zip_bombs_are_refused():
    evil = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "bbbb">]><a>&b;</a>'
    d = get("a.docx", files.edit_zip(files.docx(["x"]), {"word/document.xml": evil}))
    assert d.status == "unreadable" and "unsafe" in d.reason
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<a/>")
        z.writestr("xl/big.bin", b"\0" * 260_000_000)
    d = get("a.xlsx", b.getvalue())
    assert d.status == "unreadable" and "unusual size" in d.reason


@pytest.mark.parametrize("name,data,status,word", [
    ("plan.dwg", b"AC1027", "unsupported", "CAD"), ("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 99, "unsupported", ".xlsx"),
    ("all.rar", b"Rar!", "unsupported", "Compressed"), ("x.zip", None, "unsupported", "Compressed"), ("a.bin", b"\x01\x02", "unsupported", "cannot be read"),
    ("a.txt", b"", "unreadable", "empty"), ("locked.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "EncryptedPackage".encode("utf-16-le"), "unsupported", "password"),
])
def test_unsupported_files_say_what_to_do(name, data, status, word):
    if data is None:
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("boq.txt", "x")
        data = b.getvalue()
    d = get(name, data)
    assert d.status == status and word in d.reason


def test_picture_goes_to_the_ai_but_is_not_read():
    d = get("site.png", files.PNG, "image/png")
    assert d.status == "unreadable" and d.binary_b64 and d.mime_type == "image/png"
    assert "binary_b64" not in d.model_dump()


def test_type_comes_from_the_content_not_the_name():
    d = get("soil report.txt", files.pdf([files.SOIL]), "text/plain")
    assert d.status == "read" and d.segments[0].page == 1


def test_csv_and_text_encodings():
    d = get("a.csv", "Item;Qty\nPile dia;600 mm\n".encode("utf-16"), "text/csv")
    assert [s.text for s in d.segments] == ["Item | Qty", "Pile dia | 600 mm"] and d.segments[1].cell == "row 2"
    assert "व्यास" in get("a.txt", "पाइल का व्यास 600 mm".encode(), "text/plain").segments[0].text


def test_email_file_reports_its_own_attachments():
    from email.message import EmailMessage
    m = EmailMessage()
    m["Subject"] = "Piling at Vapi"
    m.set_content("Pile dia 600 mm.")
    m.add_attachment(b"x", maintype="application", subtype="pdf", filename="boq.pdf")
    d = get("fwd.eml", m.as_bytes(), "message/rfc822")
    assert d.status == "partial" and "boq.pdf" in d.reason and "600 mm" in d.segments[0].text


def test_too_large():
    from enquiry_mail import extract
    d = get("a.pdf", b"%PDF-" + b"0" * (extract.MAX_BYTES + 1))
    assert d.status == "unreadable" and "MB" in d.reason


def test_separate_process_gives_the_same_result_and_can_be_stopped():
    data = files.xlsx({"BOQ": files.BOQ})
    with ThreadPoolExecutor(2) as pool:
        whole = pool.submit(get, "boq.xlsx", data, XLSX, isolated=True)
        start = time.monotonic()
        short = pool.submit(get, "boq.xlsx", data, XLSX, isolated=True, timeout=0.05).result()
        assert short.status == "unreadable" and "too long" in short.reason and time.monotonic() - start < 10
        assert whole.result() == get("boq.xlsx", data, XLSX)
