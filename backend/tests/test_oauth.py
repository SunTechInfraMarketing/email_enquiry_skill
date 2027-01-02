import base64
import hashlib

import httpx
import pytest
from kit import query

from enquiry_mail import secrets
from enquiry_mail.errors import AppError
from enquiry_mail.gmail.oauth import SCOPES, OAuth, read_client_file


@pytest.fixture
def auth(google):
    now = [1000.0]
    o = OAuth("x.apps.googleusercontent.com", "http://127.0.0.1:8765/oauth/callback", client=google.http, clock=lambda: now[0])
    return o, google, now


def test_sign_in_page_asks_for_two_permissions_and_not_for_sending(auth):
    q = query(auth[0].start())
    assert q["scope"].split() == list(SCOPES) and not any("send" in s or s.endswith("mail.google.com/") or "modify" in s for s in SCOPES)
    assert q["code_challenge_method"] == "S256" and len(q["state"]) > 30 and q["redirect_uri"].startswith("http://127.0.0.1:")


def test_sign_in(auth, key_store):
    o, google, now = auth
    q = query(o.start())
    o.finish(q["state"], "code")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(google.last_form["code_verifier"].encode()).digest()).decode().rstrip("=")
    assert challenge == q["code_challenge"] and o.connected and o.token() == "access-1" and o.token() == "access-1"
    assert key_store.data == {("EnquiryMail", "google_refresh_token"): "refresh-1"}
    now[0] += 3590
    assert o.token() == "access-2" and o.token(True) == "access-3"


@pytest.mark.parametrize("how", ["unknown", "twice", "late"])
def test_state_works_once_and_expires(auth, how):
    o, _, now = auth
    state = query(o.start())["state"]
    if how == "twice":
        o.finish(state, "code")
    if how == "late":
        now[0] += 601
    with pytest.raises(AppError) as e:
        o.finish("made-up" if how == "unknown" else state, "code")
    assert e.value.kind == "bad_state"


def test_both_permissions_are_needed(auth):
    o, google, _ = auth
    google.scopes = SCOPES[0]
    with pytest.raises(AppError) as e:
        o.finish(query(o.start())["state"], "code")
    assert e.value.kind == "scopes" and not o.connected and google.calls[-1][2] == "/revoke"


def test_ended_access_asks_to_reconnect(auth):
    o, google, _ = auth
    o.finish(query(o.start())["state"], "code")
    google.refresh_ok = False
    with pytest.raises(AppError) as e:
        o.token(True)
    assert e.value.kind == "reconnect" and not o.connected


def test_network_failure_does_not_lose_the_connection(auth):
    o, google, _ = auth
    o.finish(query(o.start())["state"], "code")
    google.fail = [httpx.ConnectError("x")]
    with pytest.raises(AppError) as e:
        o.token(True)
    assert e.value.kind == "network" and o.connected


def test_disconnect(auth):
    o, google, _ = auth
    o.finish(query(o.start())["state"], "code")
    assert o.disconnect() is True and not o.connected and not secrets.get("google_refresh_token") and google.calls[-1][2] == "/revoke"
    with pytest.raises(AppError):
        o.token()


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"web": {"client_id": "x.apps.googleusercontent.com"}}', '{"installed": {"client_id": "https://evil.example"}}', '{"installed": 5}'])
def test_wrong_client_file(text):
    with pytest.raises(AppError) as e:
        read_client_file(text)
    assert e.value.kind == "client_file"
