import sqlite3

from fastapi.testclient import TestClient

from open_questions.main import create_app

MCP_HEADERS = {
    "accept": "application/json, text/event-stream",
    "content-type": "application/json",
    "mcp-protocol-version": "2025-06-18",
    "host": "localhost:8077",  # the MCP endpoint refuses other hosts (DNS-rebinding protection)
}
QUESTION = {
    "title": "Upload size limit: follow Alpha?",
    "context": "Alpha refuses files above 10 MB.",
    "projects": ["Alpha"],
    "examples": [{"label": "Alpha refuses", "content": "10000001"}],
    "repo_path": "/work/service-a",
    "branch": "feature/upload-limits",
}


def mcp_call(client, tool, **arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    response = client.post("/mcp", headers=MCP_HEADERS, json=body)
    assert response.status_code == 200, response.text
    return response.json()["result"]


def test_repo_and_branch_are_stored_searchable_and_editable(client):
    q = client.post("/api/questions", json=QUESTION).json()
    assert (q["repo_path"], q["branch"]) == (QUESTION["repo_path"], QUESTION["branch"])
    assert [x["id"] for x in client.get("/api/questions", params={"q": "upload-limits"}).json()["items"]] == [q["id"]]

    patched = client.patch(f"/api/questions/{q['id']}", json={"branch": "release/17"}).json()
    assert patched["branch"] == "release/17" and patched["repo_path"] == QUESTION["repo_path"]


def test_markdown_carries_everything_a_reader_needs(client):
    q = client.post("/api/questions", json=QUESTION).json()
    response = client.get(f"/api/questions/{q['id']}/markdown")
    assert response.headers["content-type"].startswith("text/markdown")
    text = response.text
    assert text.startswith(f"## #{q['id']} Upload size limit")
    assert "`/work/service-a` on branch `feature/upload-limits`" in text
    assert "**Alpha refuses**\n```\n10000001\n```" in text
    assert "_No decision yet._" in text
    assert client.get("/api/questions/999/markdown").status_code == 404


def test_llms_txt_points_at_the_running_app(client):
    text = client.get("/llms.txt").text
    assert "http://testserver/mcp" in text and "only after the user approves" in text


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
    }
    assert all(t["annotations"]["readOnlyHint"] for t in tools.values())

    found = mcp_call(client, "search_questions", query="upload", project="alpha")["structuredContent"]["result"]
    assert [(x["id"], x["branch"]) for x in found] == [(q["id"], QUESTION["branch"])]
    full = mcp_call(client, "get_question", question_id=q["id"])["content"][0]["text"]
    assert "### Examples" in full and f"http://localhost:8077/#id={q['id']}" in full

    unknown = mcp_call(client, "search_questions", project="Alpah")
    assert unknown["isError"] and "Known projects: Alpha, Beta" in unknown["content"][0]["text"]

    list_tools = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    foreign = client.post("/mcp", headers={**MCP_HEADERS, "host": "evil.example"}, json=list_tools)
    assert foreign.status_code == 400  # refused by the app before it reaches MCP


def test_a_database_from_an_older_version_gets_the_new_columns(tmp_path, settings):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.executescript(
            """
            CREATE TABLE questions (id INTEGER PRIMARY KEY, title VARCHAR(300) NOT NULL, context TEXT NOT NULL,
              status VARCHAR(20) NOT NULL, priority VARCHAR(10) NOT NULL, asked_to VARCHAR(120) NOT NULL,
              decision TEXT NOT NULL, source VARCHAR(20) NOT NULL, created_at DATETIME NOT NULL,
              updated_at DATETIME NOT NULL, done_at DATETIME);
            INSERT INTO questions VALUES (1, 'Old question', '', 'open', 'normal', '', '', 'user',
              '2026-12-01 10:00:00', '2026-12-01 10:00:00', NULL);
            """
        )
    with TestClient(create_app(settings, db_url=f"sqlite:///{path}")) as client:
        old = client.get("/api/questions/1").json()
        assert (old["title"], old["repo_path"], old["branch"], old["due_date"]) == ("Old question", "", "", None)
        assert client.delete("/api/questions/1").status_code == 204  # the new deleted_at column works
