"""Reads attachments. Every file ends up with a status, so nothing is dropped without being reported."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading

from ..engine.facts import type_from_name
from ..models import Document
from . import readers

MAX_BYTES = 30_000_000
MAX_PICTURE = 7_000_000  # scans larger than this are not sent to the AI
TIMEOUT = 45
_BUSY = threading.BoundedSemaphore(3)  # readers at the same time, whatever the number of checks


def read(doc_id: str, message_id: str | None, filename: str, mime_type: str, data: bytes, *, isolated: bool = True, timeout: float = TIMEOUT) -> Document:
    """Reads one file. By default in a separate process, so a damaged or hostile file cannot hang or crash the service."""
    d = Document(id=doc_id, message_id=message_id, filename=filename, mime_type=mime_type, size=len(data), document_type=type_from_name(filename))
    if not data:
        d.reason = "The file is empty."
        return d
    if len(data) > MAX_BYTES:
        d.reason = f"Larger than {MAX_BYTES // 1_000_000} MB. Open it in Gmail."
        return d
    try:
        result = _in_process(filename, mime_type, data, timeout) if isolated else readers.read(filename, mime_type, data)
    except subprocess.TimeoutExpired:
        d.reason = "Reading this file took too long. Open it in Gmail."
        return d
    except Exception:  # noqa: BLE001 - any failure means a person has to look, and the service must go on
        d.reason = "This file could not be read. Open it in Gmail."
        return d
    picture = result.pop("picture", "")
    d = Document.model_validate({**d.model_dump(), **result})
    if picture and len(data) <= MAX_PICTURE:
        d.binary_b64, d.mime_type = base64.b64encode(data).decode(), picture
    return d


def _in_process(filename: str, mime_type: str, data: bytes, timeout: float) -> dict:
    head = json.dumps({"filename": filename, "mime_type": mime_type}).encode() + b"\n"
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    with _BUSY:
        done = subprocess.run([sys.executable, "-I", "-c", _BOOT, _ROOT], input=head + data, capture_output=True, timeout=timeout, creationflags=flags, check=True)
    return json.loads(done.stdout)


_ROOT = str(__import__("pathlib").Path(__file__).resolve().parents[2])
_BOOT = "import sys; sys.path.insert(0, sys.argv[1]); from enquiry_mail.extract.readers import main; main()"
