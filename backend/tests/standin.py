"""The real service on its real port, with stand-ins for Gmail, Google sign-in, Gemini and the key store.

For the browser tests only. It reads one JSON command per line and answers with one JSON line. Nothing leaves this computer.
"""
import json
import socket
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import files  # noqa: E402
import keyring  # noqa: E402
import uvicorn  # noqa: E402
from kit import LISTS, FakeGoogle, MemoryKeyring  # noqa: E402

from enquiry_mail import config  # noqa: E402
from enquiry_mail.api import create_app, new_pairing_code  # noqa: E402
from enquiry_mail.providers.gemini import Gemini  # noqa: E402
from enquiry_mail.service import Service  # noqa: E402

FILES = {"boq": ("BOQ.xlsx", lambda: files.xlsx({"Rates": files.BOQ})), "soil": ("Soil Report.pdf", lambda: files.pdf([files.SOIL])), "scan": ("Drawing.pdf", lambda: files.pdf([None]))}


def careless(_):
    """An AI that says everything is there, with a quote that the email does not contain."""
    items = [{"item_id": i.id, "claim": "stated", "value": "yes", "unit": "", "confidence": 0.99, "reason": "", "evidence": [{"source_id": "m1", "quote": f"{i.label} is confirmed", "page": None, "sheet": None}]}
             for i in LISTS.items(["piling"]) if not i.internal]
    return {"is_enquiry": True, "checklists": ["piling"], "summary": "Everything is there.", "contact_name": "Ravi Shah", "topic": "piling", "language": "en", "findings": items}


def main() -> None:
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", config.PORT)) == 0:
            sys.exit(f"Port {config.PORT} is in use. Stop Enquiry Mail before you run the browser tests.")
    keyring.set_keyring(MemoryKeyring())
    google = FakeGoogle()
    google.gemini = careless
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        service = Service(Path(folder), http=google.http, provider_factory=lambda model, key: Gemini(key, model, client=google.http, sleep=lambda _: None), sleep=lambda _: None)
        server = uvicorn.Server(uvicorn.Config(create_app(service, config.PORT), host="127.0.0.1", port=config.PORT, log_level="warning", access_log=False))
        threading.Thread(target=server.run, daemon=True).start()

        def add(thread, message, text, files=(), **more):
            return google.add(thread, text, message_id=message, files=[{"name": FILES[f][0], "data": FILES[f][1]()} for f in files], **more)

        def drafts():
            return [{"id": d["id"], "thread": d["message"]["threadId"], "to": str(d["message"]["parsed"]["To"]), "cc": str(d["message"]["parsed"]["Cc"] or ""), "text": d["message"]["parsed"].get_body().get_content().replace("\r\n", "\n")} for d in google.drafts.values()]

        commands = {"add": add, "drafts": drafts, "code": lambda: new_pairing_code(service.folder), "calls": lambda: [" ".join(c) for c in google.calls],
                    "settings": lambda: service.status(), "stop": lambda: True}
        for line in sys.stdin:
            c = json.loads(line)
            try:
                answer = {"ok": commands[c.pop("do")](**c)}
            except Exception as e:  # noqa: BLE001 - the test shows it
                answer = {"error": repr(e)}
            print(json.dumps(answer), flush=True)
            if "stop" in line[:14]:
                break
        server.should_exit = True


if __name__ == "__main__":
    main()
