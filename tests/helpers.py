"""Helpers the tests share: making and changing questions, calling MCP tools."""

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


def mcp_call(client, tool, **arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    response = client.post("/mcp", headers=MCP_HEADERS, json=body)
    assert response.status_code == 200, response.text
    return response.json()["result"]


def mcp_create(client, **arguments):
    defaults = {"title": "Retry limit for payments", "projects": ["alpha"], "user_approved": True}
    return mcp_call(client, "create_question", **{**defaults, **arguments})
