"""AI tools: the MCP tools."""

import json
from dataclasses import replace

from fastapi.testclient import TestClient

from awaitdecision_mcp.config import Settings
from awaitdecision_mcp.main import create_app
from awaitdecision_mcp.mcp_server import create_tool
from helpers import MCP_HEADERS, QUESTION, mcp_call, mcp_create


def test_mcp_tools_read_questions(client):
    q = client.post("/api/questions", json=QUESTION).json()
    listed = client.post("/mcp", headers=MCP_HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = {t["name"]: t for t in listed.json()["result"]["tools"]}
    assert set(tools) == {
        "search_questions",
        "get_question",
        "list_projects",
        "list_decisions",
        "find_similar_questions",
        "create_question",
    }
    # Only create_question has a side effect, so clients that ask before such a tool ask the user.
    assert [n for n, t in tools.items() if not t["annotations"]["readOnlyHint"]] == ["create_question"]
    assert tools["create_question"]["annotations"]["destructiveHint"] is False

    found = mcp_call(client, "search_questions", query="upload", project="alpha")
    assert "structuredContent" not in found and len(found["content"]) == 1  # sent once, as one text block
    lines = found["content"][0]["text"].splitlines()
    assert lines[0] == "1 of 1 questions."
    assert lines[1].startswith(f"#{q['id']} Upload size limit: follow Alpha? (open, normal) · Alpha · ")
    assert "branch feature/upload-limits" in lines[1] and "asked to" not in lines[1]  # empty fields are left out
    full = mcp_call(client, "get_question", question_id=q["id"])["content"][0]["text"]
    assert "### Examples" in full and f"http://localhost:8077/#id={q['id']}" in full

    unknown = mcp_call(client, "search_questions", project="Alpah")
    assert unknown["isError"] and "Known projects: Alpha, Beta" in unknown["content"][0]["text"]

    list_tools = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    foreign = client.post("/mcp", headers={**MCP_HEADERS, "host": "evil.example"}, json=list_tools)
    assert foreign.status_code == 400  # refused by the app before it reaches MCP


def test_mcp_search_takes_every_filter(client):
    def make(title, **extra):
        return client.post("/api/questions", json={**QUESTION, "title": title, **extra}).json()

    a = make("Bank rule", asked_to="BA", priority="high", decision="Agreed", status="done")
    b = make("Balance rule", asked_to="Product owner", priority="low", kind="suggestion", due_date="2000-01-01")
    c = make("Hybrid rule", projects=["Alpha", "Beta"], topics=["Payments"])

    def ids(**arguments):
        text = mcp_call(client, "search_questions", **arguments)["content"][0]["text"]
        return [int(line.split()[0][1:]) for line in text.splitlines()[1:]]

    assert {a["id"], b["id"]} <= set(ids(query="ba"))  # free text also hits "Bank", "Balance"
    assert ids(asked_to="ba") == [a["id"]]  # the "asked to" filter, not a free-text match
    assert ids(priority="low") == [b["id"]]
    assert ids(kind="suggestion") == [b["id"]]
    assert ids(overdue=True) == [b["id"]]
    assert ids(decided=True) == [a["id"]]
    assert ids(hybrid=True) == [c["id"]]
    assert ids(topic="payments") == [c["id"]]
    assert ids(status="done") == [a["id"]]
    assert ids(sort="priority")[0] == a["id"]  # high before low


def test_mcp_results_stay_small(client):
    long = "word " * 2000
    for i in range(3):
        q = client.post("/api/questions", json={**QUESTION, "title": f"Retry policy {i}", "context": long}).json()
        client.patch(f"/api/questions/{q['id']}", json={"decision": long + "END"})

    text = mcp_call(client, "search_questions", query="retry", limit=2)["content"][0]["text"]
    assert text.startswith("2 of 3 questions; narrow the search or raise `limit` to see the other 1.")
    assert "word" not in text  # summaries carry no long text

    decisions = mcp_call(client, "list_decisions")["content"][0]["text"]
    assert "3 of 3 decisions." in decisions and "END" not in decisions and "[cut, " in decisions

    full = mcp_call(client, "get_question", question_id=q["id"])["content"][0]["text"]
    assert len(full) < 2 * len(long) and full.rstrip().endswith("END")  # the context is cut, the decision is not
    assert "[cut, " not in client.get(f"/api/questions/{q['id']}/markdown").text  # REST markdown stays whole


def test_mcp_create_question_saves_an_open_question_by_an_ai_tool(client):
    result = mcp_create(
        client,
        context="See `src/pay.py:10`.",
        topics=["Payments"],
        examples=[{"label": "Alpha retries", "content": "3"}],
        repo_path="/work/service-a",
        branch="main",
        priority="high",
    )
    assert not result.get("isError") and "structuredContent" not in result
    text = result["content"][0]["text"]
    assert text.startswith("Saved #1 Retry limit for payments (question, open): http://localhost:8077/#id=1")

    saved = client.get("/api/questions/1").json()
    assert (saved["status"], saved["decision"], saved["source"]) == ("open", "", "claude")
    assert [p["name"] for p in saved["projects"]] == ["Alpha"] and saved["topics"] == ["Payments"]
    created = client.get("/api/questions/1/history").json()[0]
    assert (created["field"], created["new"]) == ("created", "claude")


def test_mcp_create_question_safeguards(client):
    def refused(result, words):
        assert result.get("isError"), result
        assert words in result["content"][0]["text"]

    refused(mcp_create(client, user_approved=False), "only after they approve")
    refused(mcp_create(client, projects=["Nope"]), "Known projects: Alpha, Beta")
    refused(mcp_create(client, links=[{"url": "javascript:alert(1)"}]), "links.0.url")
    refused(mcp_create(client, repo_path="evil.ext/x"), "Invalid question: repo_path")
    refused(mcp_create(client, title=" "), "Invalid question: title")
    # A web page open in the browser cannot call the tool (CSRF).
    arguments = {"title": "x", "projects": ["Alpha"], "user_approved": True}
    params = {"name": "create_question", "arguments": arguments}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
    pages = ({"origin": "https://evil.example"}, {"origin": "http://localhost:3000"}, {"sec-fetch-site": "same-site"})
    for headers in pages:
        assert client.post("/mcp", headers={**MCP_HEADERS, **headers}, json=body).status_code == 403
    assert client.get("/api/questions").json()["total"] == 0

    # Status, decision and source are not arguments of the tool: whatever is sent, the question is open, undecided
    # and marked as written by an AI tool.
    assert not mcp_create(client, status="done", decision="Yes", source="user").get("isError")
    saved = client.get("/api/questions/1").json()
    assert (saved["status"], saved["decision"], saved["source"]) == ("open", "", "claude")
    refused(mcp_create(client, title="Payments retry limit"), "#1 Retry limit for payments (open)")
    assert not mcp_create(client, title="Payments retry limit", not_a_duplicate=True).get("isError")
    assert client.get("/api/questions").json()["total"] == 2


def test_mcp_create_question_is_rate_limited(settings, monkeypatch):
    monkeypatch.setattr(create_tool, "MCP_CREATE_MAX", 2)
    with TestClient(create_app(settings, db_url="sqlite://")) as c:
        c.post("/api/projects", json={"name": "Alpha"})
        for title in ("First thing", "Second matter"):
            assert not mcp_create(c, title=title).get("isError")
        third = mcp_create(c, title="Third subject")
        assert third["isError"] and "at most 2 questions per 10 minutes" in third["content"][0]["text"]
        assert c.get("/api/questions").json()["total"] == 2


def test_mcp_write_is_on_by_default(monkeypatch):
    monkeypatch.delenv("AWAITDECISION_MCP_WRITE", raising=False)
    assert Settings.from_env().mcp_write is True
    monkeypatch.setenv("AWAITDECISION_MCP_WRITE", "1")
    assert Settings.from_env().mcp_write is True
    monkeypatch.setenv("AWAITDECISION_MCP_WRITE", "0")
    assert Settings.from_env().mcp_write is False


def test_mcp_write_can_be_turned_off(settings):
    with TestClient(create_app(replace(settings, mcp_write=False), db_url="sqlite://")) as c:
        listed = c.post("/mcp", headers=MCP_HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert "create_question" not in {t["name"] for t in listed.json()["result"]["tools"]}


def test_tool_list_stays_small(client):
    listed = client.post("/mcp", headers=MCP_HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = listed.json()["result"]["tools"]
    create = next(t for t in tools if t["name"] == "create_question")["inputSchema"]
    assert "title" in create["properties"] and '"title": "' not in json.dumps(create)  # field kept, labels dropped
    assert all(len(t["description"]) <= 300 for t in tools)
    assert len(json.dumps(tools)) < 4500  # every connected chat carries this
