"""Helpers the tests share: making and changing questions, calling MCP tools."""

import json

from sqlalchemy import update

from awaitdecision_mcp.models import Question

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# The token the test fixtures write into the token file (see conftest.py).
TEST_TOKEN = "test-token-not-a-real-secret"

MCP_HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
    "mcp-protocol-version": "2025-06-18",
    "host": "localhost:8077",  # the MCP endpoint refuses other hosts (DNS-rebinding protection)
    "authorization": f"Bearer {TEST_TOKEN}",  # the MCP endpoint refuses requests without it
}


QUESTION = {
    "title": "Upload size limit: follow Alpha?",
    "context": "Alpha refuses files above 10 MB.",
    "projects": ["Alpha"],
    "examples": [{"label": "Alpha refuses", "content": "10000001"}],
    "repo_path": "/work/service-a",
    "branch": "feature/upload-limits",
}


def make(client, title="Username: which symbols?", **extra):
    response = client.post("/api/questions", json={"title": title, "projects": ["Alpha"], **extra})
    assert response.status_code == 201, response.text
    return response.json()


def patch(client, q, **body):
    response = client.patch(f"/api/questions/{q['id']}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def ids(response):
    return [q["id"] for q in response.json()["items"]]


def age(client, question_id, **times):
    """Moves a question's stored times into the past, as if it had been left alone."""
    with client.app.state.sessions() as session:
        session.execute(update(Question).where(Question.id == question_id).values(**times))
        session.commit()


INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}


def rpc_message(response) -> dict:
    """The JSON-RPC answer in a response: plain JSON, or the SSE event that carries it."""
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        events = [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]
        return next(e for e in events if "result" in e or "error" in e)
    return response.json()


def mcp_session(client) -> dict[str, str]:
    """Headers for the MCP endpoint of this test client: the token and an MCP session, started on first use (the
    endpoint keeps sessions, as an AI client expects)."""
    if not hasattr(client, "mcp_session_id"):
        response = client.post("/mcp", headers=MCP_HEADERS, json=INITIALIZE)
        assert response.status_code == 200, response.text
        client.mcp_session_id = response.headers["mcp-session-id"]
        headers = {**MCP_HEADERS, "mcp-session-id": client.mcp_session_id}
        notified = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert notified.status_code == 202, notified.text
    return {**MCP_HEADERS, "mcp-session-id": client.mcp_session_id}


def mcp_request(client, method, params=None) -> dict:
    body = {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}
    response = client.post("/mcp", headers=mcp_session(client), json=body)
    assert response.status_code == 200, response.text
    return rpc_message(response)["result"]


def mcp_call(client, tool, **arguments):
    return mcp_request(client, "tools/call", {"name": tool, "arguments": arguments})


def mcp_create(client, **arguments):
    defaults = {"title": "Retry limit for payments", "projects": ["alpha"], "user_approved": True}
    return mcp_call(client, "create_question", **{**defaults, **arguments})
