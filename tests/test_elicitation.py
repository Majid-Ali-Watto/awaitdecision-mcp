"""create_question asks the person to confirm the save when the client supports MCP elicitation. The SDK's in-process
client plays the AI tool; the callback plays the person and answers each confirmation."""

import asyncio

from mcp import Client
from mcp.types import ElicitResult, ErrorData

from awaitdecision_mcp.mcp_server import build_mcp, create_tool
from helpers import make

DRAFT = {"title": "Retry limit for payments", "projects": ["Alpha"], "context": "Alpha retries 3 times."}


def converse(sessions, steps, answers=None):
    """Runs each (tool, arguments) step against a fresh MCP server. ``answers`` is the person's answers in order (each
    an ElicitResult or ErrorData); None means the client does not support elicitation. Returns the results and the
    confirmation messages the person was shown."""
    shown: list[str] = []
    pending = iter(answers or [])

    async def on_elicit(context, params):
        shown.append(params.message)
        return next(pending)

    async def main():
        server = build_mcp(sessions)
        callback = on_elicit if answers is not None else None
        async with Client(server, elicitation_callback=callback, mode="legacy") as client:
            return [await client.call_tool(tool, arguments) for tool, arguments in steps]

    return asyncio.run(main()), shown


def accept(save: bool) -> ElicitResult:
    return ElicitResult(action="accept", content={"save": save})


def text(result) -> str:
    return result.content[0].text


def test_accepted_confirmation_saves_and_shows_the_draft(client):
    (result,), shown = converse(client.app.state.sessions, [("create_question", DRAFT)], [accept(True)])
    assert not result.is_error and text(result).startswith("Saved #1 Retry limit for payments (question, open)")
    assert len(shown) == 1
    assert "Title: Retry limit for payments" in shown[0] and "Projects: Alpha" in shown[0]
    assert "Summary: Alpha retries 3 times." in shown[0]
    saved = client.get("/api/questions/1").json()
    assert (saved["status"], saved["decision"], saved["source"]) == ("open", "", "claude")


def test_decline_cancel_and_unticked_save_nothing_and_use_no_slot(client, monkeypatch):
    monkeypatch.setattr(create_tool, "MCP_CREATE_MAX", 1)  # one slot: any call that used it would block the next
    answers = [
        ElicitResult(action="decline"),
        ElicitResult(action="cancel"),
        accept(False),
        accept(True),
    ]
    steps = [("create_question", {**DRAFT, "user_approved": True, "title": f"Draft {i}"}) for i in range(4)]
    results, shown = converse(client.app.state.sessions, steps, answers)
    assert [r.is_error for r in results] == [True, True, True, False]
    assert "Not saved: the user did not confirm" in text(results[0])
    assert text(results[3]).startswith("Saved #1 Draft 3")
    assert len(shown) == 4 and client.get("/api/questions").json()["total"] == 1


def test_similar_question_is_shown_and_the_confirmation_decides(client):
    make(client, title="Retry limit for payments", projects=["Alpha"])
    (result,), shown = converse(client.app.state.sessions, [("create_question", DRAFT)], [accept(True)])
    assert not result.is_error  # the person's accept also answers the duplicate question
    assert "Similar questions already exist" in shown[0] and "#1 Retry limit for payments (open)" in shown[0]
    assert client.get("/api/questions").json()["total"] == 2


def test_rate_limit_is_checked_before_asking(client, monkeypatch):
    monkeypatch.setattr(create_tool, "MCP_CREATE_MAX", 1)
    steps = [("create_question", {**DRAFT, "title": f"Draft {i}"}) for i in range(2)]
    results, shown = converse(client.app.state.sessions, steps, [accept(True)])
    assert text(results[0]).startswith("Saved #1")
    assert results[1].is_error and "at most 1 questions per 10 minutes" in text(results[1])
    assert len(shown) == 1  # the second draft was refused without asking the person


def test_failed_confirmation_saves_nothing(client):
    error = ErrorData(code=-32603, message="no window")
    (result,), _ = converse(client.app.state.sessions, [("create_question", DRAFT)], [error])
    assert result.is_error and "could not ask the user (no window)" in text(result)
    assert client.get("/api/questions").json()["total"] == 0


def test_client_without_elicitation_keeps_the_approval_flag(client):
    steps = [
        ("create_question", DRAFT),
        ("create_question", {**DRAFT, "user_approved": True}),
    ]
    (refused, saved), shown = converse(client.app.state.sessions, steps)
    assert refused.is_error and "only after they approve" in text(refused)
    assert text(saved).startswith("Saved #1") and shown == []
