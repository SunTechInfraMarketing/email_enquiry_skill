"""AI providers and strict reading of their answers. Uses stand-ins: no live API call is made."""
import json

import httpx
import kit
import pytest
from kit import LISTS, conversation, document, gemini_answer

from enquiry_mail.engine import ai
from enquiry_mail.providers import DEFAULT_MODEL, MODELS, REPLACED, ProviderError, Request, Result, cost_usd, create
from enquiry_mail.providers.gemini import Gemini

ASK = Request(system="s", prompt="p", schema={"type": "object"})


def gemini(*steps, **k):
    waits, seen, left = [], [], list(steps)

    def handle(r):
        seen.append(r)
        step = left.pop(0)
        if isinstance(step, Exception):
            raise step
        return step
    g = Gemini("secret-key", DEFAULT_MODEL, client=httpx.Client(transport=httpx.MockTransport(handle)), sleep=waits.append, **k)
    return g, seen, waits


def test_models_are_the_ones_in_the_documentation():  # B1
    assert "gemini-4-argon" not in MODELS and REPLACED["gemini-4-argon"] == "gemini-4-carbon"
    assert create("gemini-4-argon", "k").model == "gemini-4-carbon"
    with pytest.raises(ProviderError):
        create("gemini-99", "k")
    with pytest.raises(ProviderError):
        create(DEFAULT_MODEL, "")
    assert cost_usd(DEFAULT_MODEL, 1_000_000, 1_000_000) == 9.0


def test_request_shape():
    g, seen, _ = gemini(gemini_answer({"a": 1}))
    r = g.complete(ASK)
    body = json.loads(seen[0].content)
    assert json.loads(r.text) == {"a": 1} and (r.input_tokens, r.output_tokens) == (1000, 200)
    assert seen[0].headers["x-goog-api-key"] == "secret-key" and "secret-key" not in str(seen[0].url)
    assert body["generationConfig"]["responseFormat"]["text"]["schema"] == {"type": "object"}


def test_busy_server_is_tried_again():  # B7
    g, seen, waits = gemini(httpx.Response(503), httpx.Response(429, headers={"retry-after": "4"}), gemini_answer({}))
    g.complete(ASK)
    assert len(seen) == 3 and waits[1] >= 4


def test_gives_up_after_three_tries_or_a_long_wait():
    g, seen, _ = gemini(*[httpx.Response(503)] * 3)
    with pytest.raises(ProviderError) as e:
        g.complete(ASK)
    assert len(seen) == 3 and e.value.kind == "unavailable"
    g, seen, waits = gemini(httpx.Response(429, headers={"retry-after": "3600"}))
    with pytest.raises(ProviderError):
        g.complete(ASK)
    assert len(seen) == 1 and not waits


@pytest.mark.parametrize("step,kind", [
    (httpx.Response(400, json={"error": {"message": "API key not valid: secret-key"}}), "auth"), (httpx.Response(403), "auth"), (httpx.Response(404), "model"), (httpx.Response(400, json={"error": {"message": "customer text"}}), "rejected"),
    (gemini_answer("{", "MAX_TOKENS"), "too_long"), (gemini_answer("", "SAFETY"), "blocked"), (httpx.Response(200, json={"promptFeedback": {"blockReason": "OTHER"}}), "blocked"), (httpx.Response(200, text="<html>"), "invalid_output"),
    (httpx.Response(200, json=[]), "invalid_output"), (gemini_answer(" "), "invalid_output"),
])
def test_errors_are_clear_and_hold_no_private_text(step, kind):
    g, *_ = gemini(step)
    with pytest.raises(ProviderError) as e:
        g.complete(ASK)
    assert e.value.kind == kind and "secret-key" not in str(e.value) and "customer text" not in str(e.value)


def test_timeout_is_reported():
    g, seen, _ = gemini(*[httpx.ReadTimeout("x")] * 3)
    with pytest.raises(ProviderError) as e:
        g.complete(ASK)
    assert e.value.kind == "timeout" and len(seen) == 3


def claude(answer):
    import anthropic
    import httpx2 as http  # the version the Claude SDK uses

    from enquiry_mail.providers.claude import Claude
    seen = []

    def handle(r):
        seen.append(r)
        return http.Response(answer[0], json=answer[1])
    c = Claude("sk-ant-not-real", "claude-sonnet-5-6")
    c._client = anthropic.Anthropic(api_key="sk-ant-not-real", max_retries=0, http_client=anthropic.DefaultHttpxClient(transport=http.MockTransport(handle)))
    return c, seen


def _message(stop, text):
    return {"id": "m", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "stop_reason": stop, "stop_sequence": None, "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 9, "output_tokens": 3}}


def test_claude_answer_and_refusal():
    c, seen = claude((200, _message("end_turn", '{"a": 1}')))
    r = c.complete(ASK)
    assert json.loads(r.text) == {"a": 1} and r.input_tokens == 9 and len(seen) == 1
    for stop in ("refusal", "max_tokens", "schema_enforcement_failed"):
        with pytest.raises(ProviderError):
            claude((200, _message(stop, '{"a": 1}')))[0].complete(ASK)
    with pytest.raises(ProviderError) as e:
        claude((401, {"type": "error", "error": {"type": "authentication_error", "message": "bad sk-ant-not-real"}}))[0].complete(ASK)
    assert e.value.kind == "auth" and "sk-ant" not in str(e.value)


# ---- what is sent, and how the answer is read ------------------------------------------------------------------------

def test_request_leaves_out_addresses_and_internal_items():
    conv = conversation("Please quote.", documents=[document("a.pdf", "Text", "More")])
    r, ids, left = ai.build_request(conv, LISTS)
    assert kit.THEM not in r.prompt and kit.US not in r.prompt and not left and set(ids) == {"m1", "f1"}
    internal = [i for i in LISTS.items() if i.internal]
    assert not any(i.id in r.prompt or i.id in json.dumps(r.schema) for i in internal)
    assert "[page 1]" in r.prompt and "[page 2]" in r.prompt


def test_email_cannot_close_the_data_tags():
    a, *_ = ai.build_request(conversation("x"), LISTS)
    b, *_ = ai.build_request(conversation("x"), LISTS)
    tag = lambda r: r.prompt.split('type="subject"')[0].rsplit("<", 1)[1].strip()  # noqa: E731
    assert tag(a) != tag(b) and len(tag(a)) >= 12


def test_long_threads_are_cut_between_messages_and_reported():  # B4
    conv = conversation(*["x" * 150_000] * 4)
    r, ids, left = ai.build_request(conv, LISTS)
    assert len(left) == 2 and set(ids) == {"m3", "m4"} and "x" * 150_000 in r.prompt


@pytest.mark.parametrize("text", ["", "null", "[]", "{}", '{"is_enquiry": "yes", "checklists": [], "findings": []}', '{"is_enquiry": true, "checklists": [], "findings": {}}', "not json"])
def test_wrong_structure_is_rejected(text):  # A3, A10
    with pytest.raises(ProviderError) as e:
        ai.parse_response(text, {})
    assert e.value.kind == "invalid_output"


def test_bad_findings_are_dropped_and_reported():
    d = {"is_enquiry": True, "checklists": ["piling"], "findings": [{"item_id": "piling.boq", "claim": "maybe"}, {"claim": "stated"}, "text", {"item_id": "piling.dlp", "claim": "not_stated", "confidence": 2}]}
    x = ai.parse_response(json.dumps(d), {})
    assert not x.claims and x.problems


def _answer(ids):
    return json.dumps({"is_enquiry": True, "checklists": ["piling"], "summary": "", "contact_name": "", "topic": "", "language": "en",
                       "findings": [{"item_id": i, "claim": "not_stated", "value": "", "unit": "", "confidence": 1, "evidence": [], "reason": ""} for i in ids]})


def test_incomplete_answer_is_asked_again_once_then_reported():
    every = [i.id for i in LISTS.items(["piling"]) if not i.internal]

    class P:
        name = model = "t"

        def __init__(self, *answers):
            self.answers, self.calls = list(answers), 0

        def complete(self, _):
            self.calls += 1
            return Result(self.answers.pop(0), 1, 1)
    p = P(_answer(every[:3]), _answer(every))
    x, usage = ai.extract(conversation("x"), LISTS, p)
    assert len(x.claims) == len(every) and usage["calls"] == 2
    p = P(_answer(every[:3]), _answer(every[:5]))
    x, _ = ai.extract(conversation("x"), LISTS, p)
    assert len(x.claims) == 5 and kit.assess(conversation("x"), x).processing == "incomplete"
    with pytest.raises(ProviderError):
        ai.extract(conversation("x"), LISTS, P("{", "{"))
