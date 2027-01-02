"""The MCP server through a real MCP client."""
import asyncio
import json

import kit
import pytest
from mcp import Client
from mcp.types import ElicitResult

from enquiry_mail.mcp_server import create_server


def talk(service, work, **k):
    async def run():
        async with Client(create_server(service), **k) as c:
            return await work(c)
    return asyncio.run(run())


def data(result):
    assert not result.is_error, result.content
    return result.structured_content or json.loads(result.content[0].text)


def test_tools_cannot_send_or_change_settings(service):
    tools = talk(service, lambda c: c.list_tools()).tools
    assert {t.name for t in tools} == {"get_checklists", "check_gmail_conversation", "check_email_text", "get_check", "write_reply", "check_reply"}
    assert all(t.annotations.read_only_hint for t in tools)
    service.update_settings({"mcp_drafts": True})
    assert "save_gmail_draft" in {t.name for t in talk(service, lambda c: c.list_tools()).tools}


def test_same_result_as_the_extension(service, google):
    google.add("t1", "Please quote for piling at Vapi. Duration is 4 months.")

    async def work(c):
        r = data(await c.call_tool("check_gmail_conversation", {"thread_id": "t1"}))
        reply = data(await c.call_tool("write_reply", {"id": r["id"]}))
        return r, reply, data(await c.call_tool("check_reply", {"id": r["id"], "text": "We have received all your details."})), data(await c.call_tool("get_checklists", {}))
    r, reply, issues, lists = talk(service, work)
    mine = service.record(r["id"]).assessment
    assert [(f["field_id"], f["status"]) for f in r["assessment"]["findings"]] == [(f.field_id, f.status.value) for f in mine.findings]
    assert reply["text"] == service.write_reply(r["id"]).text and issues["issues"][0]["code"] == "false_complete" and len(lists["checklists"]) == 3


def test_errors_are_answers_not_crashes(service):
    async def work(c):
        return [data(await c.call_tool("get_check", {"id": "none"})), data(await c.call_tool("check_email_text", {"text": " "})), data(await c.call_tool("check_gmail_conversation", {"thread_id": "gone"}))]
    a, b, c = talk(service, work)
    assert a["error"]["kind"] == "expired" and b["error"]["kind"] == "empty" and c["error"]["kind"] == "not_found"


@pytest.mark.parametrize("answer,saved", [(None, 0), (ElicitResult(action="decline"), 0), (ElicitResult(action="accept", content={"approve": False}), 0), (ElicitResult(action="accept", content={"approve": True}), 1)])
def test_draft_needs_the_persons_yes(service, google, answer, saved):
    google.add("t1", "Please quote for piling at Vapi.")
    service.update_settings({"mcp_drafts": True})
    shown = []

    async def ask(_, params):
        shown.append(params.message)
        return answer

    async def work(c):
        r = data(await c.call_tool("check_gmail_conversation", {"thread_id": "t1"}))
        bad = data(await c.call_tool("save_gmail_draft", {"id": r["id"], "text": "A rig is available."}))
        assert bad["error"]["kind"] in ("needs_review", "approval")
        return data(await c.call_tool("save_gmail_draft", {"id": r["id"], "text": "Please share the BOQ."}))
    out = talk(service, work, **({"elicitation_callback": ask} if answer else {}))
    assert len(google.drafts) == saved and ("error" in out) == (not saved)
    if answer:
        assert len(shown) == 1 and "Please share the BOQ." in shown[0] and kit.THEM in shown[0]
