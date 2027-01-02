"""One reader for each file type. Each returns {status, reason, segments, details} and, for scans, {picture: type}.

File names are only hints. The type is taken from the content.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import date, datetime, time
from xml.etree import ElementTree

MAX_PAGES = 200
MAX_ROWS = 5_000
MAX_CHARS = 1_500_000
MAX_UNPACKED, MAX_XML = 250_000_000, 60_000_000  # all files inside an Office file, and the part that has to be parsed
MAX_MEMORY = 1_500_000_000
BIG_PICTURE = 40_000  # smaller pictures in Office files are logos and icons


class Unreadable(Exception):
    """Carries the reason shown to the person."""


def read(filename: str, mime_type: str, data: bytes) -> dict:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    try:
        if data[:1024].lstrip()[:5] == b"%PDF-" or b"%PDF-" in data[:1024]:
            return _pdf(data)
        if data[:4] == b"PK\x03\x04":
            return _zip(data)
        for magic, kind in ((b"\x89PNG\r\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg")):
            if data.startswith(magic):
                return _picture(kind)
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return _picture("image/webp")
        if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            return _unsupported(_old_office(data, ext))
        if mime_type.startswith("image/") or ext in ("tif", "tiff", "bmp", "gif", "heic"):
            return _unsupported("This kind of picture cannot be read. Open it in Gmail.", "unreadable")
        if ext in ("dwg", "dxf", "rvt", "skp", "step", "stp"):
            return _unsupported("CAD drawings cannot be read. Open it, or ask for a PDF.")
        if ext in ("rar", "7z", "gz", "tar", "tgz"):
            return _unsupported("Compressed folders are not opened. Open it and check the files inside.")
        if ext in ("csv", "tsv") or mime_type in ("text/csv", "text/tab-separated-values"):
            return _csv(_decode(data))
        if ext == "eml" or mime_type == "message/rfc822":
            return _email(data)
        if ext in ("html", "htm") or mime_type == "text/html":
            from ..gmail.parse import html_to_text
            return _plain(html_to_text(_decode(data))[0])
        if ext in ("txt", "text", "md", "log") or mime_type == "text/plain":
            return _plain(_decode(data))
    except Unreadable as e:
        return _unsupported(str(e), "unreadable")
    return _unsupported("This file type cannot be read. Open it in Gmail.")


def _unsupported(reason: str, status: str = "unsupported") -> dict:
    return {"status": status, "reason": reason, "segments": []}


def _picture(kind: str) -> dict:
    return {"status": "unreadable", "reason": "This is a picture, so its text cannot be checked automatically.", "segments": [], "picture": kind}


def _result(segments: list[dict], problems: list[str], details: dict | None = None) -> dict:
    """"read" means all of it was read. Any problem makes it "partial"."""
    total, kept = 0, []
    for s in segments:
        total += len(s["text"])
        if total > MAX_CHARS:
            problems.append("It is too long, so the end was not read.")
            break
        kept.append(s)
    if not kept:
        return {"status": "unreadable", "reason": " ".join(problems) or "No text was found in this file.", "segments": [], "details": details or {}}
    return {"status": "partial" if problems else "read", "reason": " ".join(problems), "segments": kept, "details": details or {}}


# ---- PDF ---------------------------------------------------------------------------------------------------------

def _pdf(data: bytes) -> dict:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise Unreadable("This PDF has a password. Ask the customer for it.")
        count = len(reader.pages)
    except Unreadable:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, RecursionError, NotImplementedError):
        raise Unreadable("This PDF is damaged or protected. Open it in Gmail.") from None
    segments, unread, problems = [], [], []
    for n in range(min(count, MAX_PAGES)):
        try:
            text = _page_text(reader.pages[n])
        except Exception:  # noqa: BLE001 - one bad page must not lose the others
            text = ""
        if len(re.sub(r"[\W_]", "", text)) < 15 or _garbled(text):
            unread.append(n + 1)
        else:
            segments.append({"text": text, "page": n + 1})
    if count > MAX_PAGES:
        problems.append(f"Only the first {MAX_PAGES} of {count} pages were read.")
    if unread and not segments:
        return {"status": "unreadable", "reason": "This PDF is a scan or drawing with no readable text.", "segments": [], "details": {"pages": count}, "picture": "application/pdf"}
    if unread:
        problems.append(f"Page{'s' if len(unread) > 1 else ''} {_ranges(unread)} could not be read. {'They' if len(unread) > 1 else 'It'} may be scanned, a drawing or blank.")
    out = _result(segments, problems, {"pages": count})
    if unread:
        out["picture"] = "application/pdf"
    return out


def _page_text(page) -> str:
    """Keeps table rows on one line. Falls back to plain order if the layout cannot be worked out."""
    try:
        text = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
    except Exception:  # noqa: BLE001
        text = ""
    if len(text.strip()) < 15:
        text = page.extract_text() or ""
    return "\n".join(re.sub(r"[ \t]{3,}", " | ", x.strip()) for x in text.splitlines() if x.strip())


def _garbled(text: str) -> bool:
    """Some PDFs give symbols instead of letters, because the font has no character map."""
    seen = re.sub(r"\s", "", text)
    odd = sum(c == "\ufffd" or "\ue000" <= c <= "\uf8ff" or (ord(c) < 32) for c in seen)
    return bool(seen) and (odd / len(seen) > 0.2 or len(re.findall(r"/?\(?cid:\d+|/g\d+|/uni[0-9A-F]{4}", text)) > 10)


def _ranges(pages: list[int]) -> str:
    out, start = [], None
    for n, p in enumerate(pages):
        start = p if start is None else start
        if n + 1 == len(pages) or pages[n + 1] != p + 1:
            out.append(str(start) if start == p else f"{start}-{p}")
            start = None
    return ", ".join(out[:12]) + (" and more" if len(out) > 12 else "")


# ---- Office files ------------------------------------------------------------------------------------------------

def _zip(data: bytes) -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, ValueError, NotImplementedError):
        raise Unreadable("This file is damaged. Ask the customer to send it again.") from None
    names = {i.filename for i in infos}
    kind = "docx" if "word/document.xml" in names else "xlsx" if "xl/workbook.xml" in names else "xlsb" if "xl/workbook.bin" in names else ""
    if not kind:
        return _unsupported("Compressed folders are not opened. Open it and check the files inside.")
    if kind == "xlsb":
        return _unsupported("This Excel format cannot be read. Ask for an .xlsx file.")
    xml = [i for i in infos if i.filename.lower().endswith((".xml", ".rels"))]
    if sum(i.file_size for i in infos) > MAX_UNPACKED or sum(i.file_size for i in xml) > MAX_XML or len(infos) > 5_000:
        raise Unreadable("This file unpacks to an unusual size, so it was not opened.")
    for i in xml:  # Office files never declare entities. One that does is trying to attack the reader.
        try:
            whole = z.read(i).replace(b"\x00", b"").upper()
        except (zipfile.BadZipFile, EOFError, RuntimeError, NotImplementedError, zlib.error):
            raise Unreadable("This file is damaged. Ask the customer to send it again.") from None
        if b"<!DOCTYPE" in whole or b"<!ENTITY" in whole:
            raise Unreadable("This file contains unsafe content, so it was not opened.")
    try:
        return _docx(z, infos) if kind == "docx" else _xlsx(data, infos)
    except (ElementTree.ParseError, KeyError, ValueError, zipfile.BadZipFile, EOFError, TypeError, AttributeError):
        raise Unreadable("This file is damaged. Ask the customer to send it again.") from None


def _pictures(infos, folder: str) -> int:
    return sum(i.filename.startswith(folder) and i.file_size >= BIG_PICTURE for i in infos)


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx(z: zipfile.ZipFile, infos) -> dict:
    """Text and tables in order. Deleted text in tracked changes is left out, and inserted text is kept."""
    root = ElementTree.fromstring(z.read("word/document.xml"))
    body = root.find(f"{W}body")
    pages: dict[int, list[str]] = {1: []}
    state = {"page": 1, "marked": False}

    def paragraph(p) -> str:
        out = []

        def visit(e):
            if e.tag in (f"{W}del", f"{W}moveFrom") or e.tag.endswith("}Fallback"):
                return
            if e.tag == f"{W}t":
                out.append(e.text or "")
            elif e.tag in (f"{W}tab", f"{W}cr"):
                out.append(" ")
            elif e.tag == f"{W}lastRenderedPageBreak" or (e.tag == f"{W}br" and e.get(f"{W}type") == "page"):
                if e.tag == f"{W}lastRenderedPageBreak" or not state["marked"]:
                    state["page"] += 1
                state["marked"] = e.tag == f"{W}lastRenderedPageBreak" or state["marked"]
            elif e.tag == f"{W}br":
                out.append("\n")
            for c in e:
                visit(c)
        visit(p)
        return "".join(out).strip()

    def add(text: str):
        if text:
            pages.setdefault(state["page"], []).append(text)

    def block(parent):
        for e in parent:
            if e.tag == f"{W}p":
                add(paragraph(e))
            elif e.tag == f"{W}tbl":
                for row in e.iter(f"{W}tr"):
                    cells = [" ".join(t for t in (paragraph(p) for p in c.iter(f"{W}p")) if t) for c in row.findall(f"{W}tc")]
                    if any(cells):
                        add(" | ".join(cells))
            elif e.tag in (f"{W}sdt", f"{W}sdtContent", f"{W}ins", f"{W}moveTo"):
                block(e)
    block(body)
    for name in sorted(i.filename for i in infos if re.fullmatch(r"word/(header|footer|footnotes|endnotes)\d*\.xml", i.filename)):
        text = "\n".join(t for t in (paragraph(p) for p in ElementTree.fromstring(z.read(name)).iter(f"{W}p")) if t)
        if text:
            pages.setdefault(1, []).append(text)
    exact = state["page"] > 1
    segments = [{"text": "\n".join(lines), **({"page": n} if exact else {})} for n, lines in sorted(pages.items()) if lines]
    count = _pictures(infos, "word/media/")
    problems = [f"It also contains {count} picture{'s' if count > 1 else ''} that could not be read."] if count else []
    return _result(segments, problems)


def _cell(value, number_format: str) -> str:
    """Shows a value the way a person sees it in Excel, as far as its meaning goes."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return f"{value.day} {value:%B %Y}" + (f" {value:%H:%M}" if value.time() != time() else "")
    if isinstance(value, date):
        return f"{value.day} {value:%B %Y}"
    if isinstance(value, (int, float)):
        if "%" in (number_format or ""):
            return f"{round(value * 100, 6):g}%"
        return f"{round(value, 6):.10g}" if isinstance(value, float) else str(value)
    return re.sub(r"\s+", " ", str(value)).strip()


def _xlsx(data: bytes, infos) -> dict:
    import openpyxl
    from openpyxl.utils import get_column_letter
    values = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
    formulas = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    segments, problems, sheets, hidden, rows, empty_formulas, stop = [], [], [], [], 0, 0, False
    for ws in values.worksheets:
        sheets.append(ws.title)
        if ws.sheet_state != "visible":
            hidden.append(ws.title)
        for shown, source in zip(ws.iter_rows(), formulas[ws.title].iter_rows()):
            cells = []
            for a, b in zip(shown, source):
                if a.value is None:
                    empty_formulas += isinstance(b.value, str) and b.value.startswith("=")
                    continue
                if text := _cell(a.value, a.number_format):
                    cells.append((a.column, a.row, text))
            if not cells:
                continue
            rows += 1
            if rows > MAX_ROWS:
                stop = True
                break
            first, last = cells[0], cells[-1]
            ref = f"{get_column_letter(first[0])}{first[1]}" + (f":{get_column_letter(last[0])}{last[1]}" if len(cells) > 1 else "")
            segments.append({"text": " | ".join(c[2] for c in cells), "sheet": ws.title, "cell": ref})
        if stop:
            problems.append(f"Only the first {MAX_ROWS} rows were read.")
            break
    if empty_formulas:
        problems.append(f"{empty_formulas} formula{'s have' if empty_formulas > 1 else ' has'} no saved result. Open the file in Excel to see {'them' if empty_formulas > 1 else 'it'}.")
    if count := _pictures(infos, "xl/media/"):
        problems.append(f"It also contains {count} picture{'s' if count > 1 else ''} that could not be read.")
    return _result(segments, problems, {"sheets": sheets, "hidden_sheets": hidden})


def _old_office(data: bytes, ext: str) -> str:
    if "EncryptedPackage".encode("utf-16-le") in data:
        return "This file has a password. Ask the customer for it."
    if ext == "msg":
        return "Outlook message files cannot be read. Open it in Outlook."
    newer = {"xls": ".xlsx", "doc": ".docx", "ppt": "PDF"}.get(ext)
    return f"This is an old Office format. Open it, or save it as {newer}." if newer else "This file type cannot be read. Open it in Gmail."


# ---- text --------------------------------------------------------------------------------------------------------

def _decode(data: bytes) -> str:
    for mark, name in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            return data.decode(name, errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _plain(text: str) -> dict:
    return _result([{"text": text}] if text.strip() else [], [])


def _csv(text: str) -> dict:
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    segments, problems = [], []
    try:
        for n, row in enumerate(csv.reader(io.StringIO(text), dialect), 1):
            if len(segments) >= MAX_ROWS:
                problems.append(f"Only the first {MAX_ROWS} rows were read.")
                break
            if cells := [c.strip() for c in row if c.strip()]:
                segments.append({"text": " | ".join(cells), "cell": f"row {n}"})
    except csv.Error:
        problems.append("Part of this file could not be read.")
    return _result(segments, problems)


def _email(data: bytes) -> dict:
    """An email sent as a file. Its own attachments are reported, not opened."""
    from email import message_from_bytes, policy

    from ..gmail.parse import html_to_text
    m = message_from_bytes(data, policy=policy.default)
    part = m.get_body(preferencelist=("plain", "html"))
    text = part.get_content() if part else ""
    if part and part.get_content_type() == "text/html":
        text = html_to_text(text)[0]
    inside = [a.get_filename() or "a file" for a in m.iter_attachments()]
    problems = [f"It has its own attachments, which were not opened: {', '.join(inside[:5])}."] if inside else []
    return _result([{"text": f"Subject: {m.get('subject', '')}\n{text}".strip()}], problems)


def limit_memory(size: int) -> None:
    """A small file can unpack into gigabytes. Past this limit this process fails, and the computer does not notice."""
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (size, size))
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD), ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t),
                    ("processes", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags, limits.process_memory = 0x100, size  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    if not (job and kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError("The memory limit could not be set.")


def main() -> None:
    """Runs in the separate process: one line of JSON and the file come in, JSON goes out."""
    limit_memory(MAX_MEMORY)
    head = json.loads(sys.stdin.buffer.readline())
    result = read(head["filename"], head["mime_type"], sys.stdin.buffer.read())
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8", "replace"))
