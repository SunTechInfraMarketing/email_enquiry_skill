import sys
from pathlib import Path

import keyring
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]


@pytest.fixture(autouse=True)
def key_store():
    """Tests never touch this computer's real key store."""
    from kit import MemoryKeyring
    before, mine = keyring.get_keyring(), MemoryKeyring()
    keyring.set_keyring(mine)
    yield mine
    keyring.set_keyring(before)


@pytest.fixture
def google():
    from kit import FakeGoogle
    return FakeGoogle()


@pytest.fixture
def service(tmp_path, google):
    """A service with Gmail connected to the stand-in, and no AI."""
    from kit import query

    from enquiry_mail.providers.gemini import Gemini
    from enquiry_mail.service import Service
    s = Service(tmp_path, http=google.http, provider_factory=lambda model, key: Gemini(key, model, client=google.http, sleep=lambda _: None), isolated=False, sleep=lambda _: None)
    s.set_google_client('{"installed": {"client_id": "x.apps.googleusercontent.com", "client_secret": "not-real"}}')
    s.finish_google(query(s.oauth.start())["state"], "code")
    s.update_settings({"our_domains": ["contractor.example"]})
    google.calls.clear()
    yield s
    s._pool.shutdown()
