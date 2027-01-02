"""The HTTP interface: who may call it, and what it refuses."""
import kit
import pytest
from fastapi.testclient import TestClient

from enquiry_mail import api, secrets

EXT, OTHER = "chrome-extension://" + "a" * 32, "chrome-extension://" + "b" * 32


@pytest.fixture
def http(service):
    return TestClient(api.create_app(service, 8765), base_url="http://127.0.0.1:8765", raise_server_exceptions=False)


@pytest.fixture
def paired(http, service, tmp_path):
    token = http.post("/v1/pair", json={"code": api.new_pairing_code(tmp_path)}, headers={"origin": EXT}).json()["token"]
    http.headers.update({"authorization": f"Bearer {token}", "origin": EXT})
    return http


def kind(r):
    return r.json()["error"]["kind"]


def test_nothing_works_before_pairing(http):
    for path in ("/v1/status", "/v1/checklist", "/v1/activity"):
        assert http.get(path).status_code == 401
    assert http.get("/health").json()["app"] == "enquiry-mail" and http.get("/docs").status_code in (401, 404) and http.get("/openapi.json").status_code in (401, 404)


def test_web_pages_and_other_extensions_are_refused(paired):
    for origin in ("https://evil.example", "null", OTHER, "https://mail.google.com"):
        r = paired.get("/v1/status", headers={"origin": origin})
        assert r.status_code == 403 and "access-control-allow-origin" not in r.headers
    assert paired.get("/v1/status").status_code == 200
    assert paired.options("/v1/status", headers={"origin": "https://evil.example", "access-control-request-method": "GET"}).status_code == 403


def test_dns_rebinding_is_refused(paired):
    for host in ("evil.example", "evil.example:8765", "127.0.0.1", "127.0.0.1:9999"):
        assert paired.get("/health", headers={"host": host}).status_code == 421


def test_pairing_code_rules(http, service, tmp_path):
    code = api.new_pairing_code(tmp_path)
    assert http.post("/v1/pair", json={"code": code}, headers={"origin": "https://evil.example"}).status_code == 403
    assert http.post("/v1/pair", json={"code": code}).status_code == 403
    for _ in range(5):
        assert http.post("/v1/pair", json={"code": "x"}, headers={"origin": EXT}).status_code == 403
    assert http.post("/v1/pair", json={"code": code}, headers={"origin": EXT}).status_code == 403  # locked after five tries
    code = api.new_pairing_code(tmp_path)
    assert code not in (tmp_path / "pairing.json").read_text()
    token = http.post("/v1/pair", json={"code": f"{code[:4]} {code[4:]}"}, headers={"origin": EXT}).json()["token"]
    assert http.post("/v1/pair", json={"code": code}, headers={"origin": EXT}).status_code == 403  # used
    assert token not in secrets.get("pairing_token_hash")
    late = api.new_pairing_code(tmp_path, clock=lambda: 0)
    assert http.post("/v1/pair", json={"code": late}, headers={"origin": EXT}).status_code == 403


def test_wrong_token(paired):
    for h in ("", "Bearer ", "Bearer x", "Basic abc"):
        assert paired.get("/v1/status", headers={"authorization": h}).status_code == 401


def test_keys_are_write_only(paired):
    key = "AIza" + "k" * 35
    r = paired.put("/v1/keys/gemini_api_key", json={"value": key})
    assert r.json()["keys"]["gemini_api_key"] is True and key not in r.text
    assert key not in paired.get("/v1/status").text
    assert paired.put("/v1/keys/google_refresh_token", json={"value": key}).status_code == 404
    assert paired.put("/v1/keys/gemini_api_key", json={"value": ""}).json()["keys"]["gemini_api_key"] is False


def test_invalid_requests_do_not_echo_their_content(paired):
    for path, body in (("/v1/analyses", {"thread_id": "../../secret-text"}), ("/v1/analyses", {"thread_id": "t1", "send": True}), ("/v1/analyses/page", {"messages": "secret-text"}), ("/v1/analyses", [])):
        r = paired.post(path, json=body)
        assert r.status_code == 422 and "secret-text" not in r.text
    assert paired.patch("/v1/settings", json={"extension_origin": OTHER}).status_code == 422


def test_large_bodies_are_refused(paired, monkeypatch):
    assert paired.post("/v1/analyses", content=b"x" * (api.BODY_LIMIT + 1)).status_code == 413
    monkeypatch.setattr(api, "BODY_LIMIT", 1000)

    def chunks():
        for _ in range(10):
            yield b"x" * 500
    assert paired.post("/v1/analyses", content=chunks()).status_code == 413


def test_journey(paired, google):
    google.add("t1", "Please quote for piling at Vapi. Duration is 4 months.")
    r = paired.post("/v1/analyses", json={"thread_id": "t1", "automatic": True}).json()
    done = paired.get(f"/v1/analyses/{r['id']}?wait=20")
    a = done.json()
    assert a["status"] == "done" and a["assessment"]["is_enquiry"] and a["recipient"]["to"] == kit.THEM and done.headers["cache-control"] == "no-store"
    base = f"/v1/analyses/{r['id']}"
    assert paired.post(f"{base}/review", json={"field_id": "piling.boq", "decision": "found", "value": "sent by hand"}).status_code == 200
    reply = paired.post(f"{base}/reply", json={"selected": ["piling.soil_report"]}).json()
    assert "soil" in reply["text"] and paired.post(f"{base}/check-reply", json={"text": "A rig is available."}).json()["issues"][0]["code"] == "availability"
    assert kind(paired.post(f"{base}/draft", json={"text": reply["text"], "approved": False})) == "approval"
    assert paired.post(f"{base}/draft", json={"text": reply["text"], "approved": True}).json()["created"]
    assert kind(paired.post(f"{base}/draft", json={"text": "Other text", "approved": True})) == "unchecked"
    paired.post(f"{base}/check-reply", json={"text": "Other text"})
    assert kind(paired.post(f"{base}/draft", json={"text": "Other text", "approved": True})) == "draft_exists"
    assert {e["event"] for e in paired.get("/v1/activity").json()["events"]} >= {"checked", "reviewed", "draft_saved"}
    assert paired.get("/v1/analyses/none").status_code == 404


def test_sign_in_page(paired, service):
    url = paired.post("/v1/gmail/connect").json()["url"]
    r = paired.get("/oauth/callback", params={"state": kit.query(url)["state"], "code": "c"}, headers={"origin": "", "authorization": ""})
    assert r.status_code == 200 and "Gmail is connected" in r.text
    bad = paired.get("/oauth/callback", params={"state": "<script>", "code": "c"})
    assert bad.status_code == 400 and "<script>" not in bad.text
    assert "did not allow" in paired.get("/oauth/callback", params={"error": "access_denied"}).text


def test_unknown_errors_hide_details(paired, service, caplog, monkeypatch):
    monkeypatch.setattr(service, "status", lambda: (_ for _ in ()).throw(RuntimeError("customer text")))
    r = paired.get("/v1/status")
    assert r.status_code == 500 and "customer text" not in r.text and "customer text" not in "".join(x.getMessage() for x in caplog.records)
    # Nothing may reach the web server, which would write the message to its own log.
    strict = TestClient(api.create_app(service, 8765), base_url="http://127.0.0.1:8765", raise_server_exceptions=True, headers=dict(paired.headers))
    assert strict.get("/v1/status").status_code == 500


def test_the_service_proves_who_it_is(http, paired):
    """AUDIT D8: on a shared computer another program could take the port and receive the token."""
    import hashlib
    import hmac
    token = paired.headers["authorization"][7:]
    nonce = "ab" * 16
    proof = hmac.new(hashlib.sha256(token.encode()).digest(), nonce.encode(), "sha256").hexdigest()
    assert paired.get(f"/health?nonce={nonce}").json()["proof"] == proof
    assert "proof" not in paired.get("/health").json() and paired.get("/health?nonce=XYZ").status_code == 422


def test_a_checklist_cannot_bring_its_own_search_patterns(paired):
    """AUDIT D9: a shared settings file could contain patterns that hang the check or match anything."""
    evil = {"schema_version": 1, "checklists": [{"id": "piling", "label": "Piling", "items": [{"id": "piling.boq", "label": "BOQ", "value_pattern": "(a+)+$"}]}]}
    assert paired.put("/v1/checklist", json={"checklist": evil}).status_code == 422
    assert "raw" not in paired.get("/v1/checklist").json()


def test_no_route_can_send(service):
    assert not [r.path for r in api.create_app(service, 1).routes if "send" in getattr(r, "path", "")]
