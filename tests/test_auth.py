"""The bearer token of the MCP endpoint: the refusals, the token file, regenerating it, and the CLI that shows it."""

import stat

from fastapi.testclient import TestClient

from awaitdecision_mcp.__main__ import main
from awaitdecision_mcp.auth import load_or_create_token, regenerate_token, token_matches
from awaitdecision_mcp.config import Settings
from awaitdecision_mcp.main import create_app
from helpers import MCP_HEADERS, TEST_TOKEN

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
}


def without_auth() -> dict[str, str]:
    return {k: v for k, v in MCP_HEADERS.items() if k != "authorization"}


def test_no_token_is_refused_before_mcp(client: TestClient):
    response = client.post("/mcp", headers=without_auth(), json=INITIALIZE)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert "bearer token" in response.json()["detail"]
    # Nothing was run: a write tool called without the token saves nothing.
    body = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "create_question",
            "arguments": {"title": "x", "projects": ["Alpha"], "user_approved": True},
        },
    }
    assert client.post("/mcp", headers=without_auth(), json=body).status_code == 401
    assert client.get("/api/questions").json()["total"] == 0


def test_wrong_tokens_are_refused(client: TestClient):
    for value in ("Bearer wrong", f"Bearer {TEST_TOKEN}x", f"Basic {TEST_TOKEN}", TEST_TOKEN, "Bearer ", ""):
        headers = {**without_auth(), "authorization": value}
        assert client.post("/mcp", headers=headers, json=INITIALIZE).status_code == 401, value


def test_every_method_on_mcp_needs_the_token(client: TestClient):
    assert client.get("/mcp", headers=without_auth()).status_code == 401
    assert client.delete("/mcp", headers=without_auth()).status_code == 401
    assert client.request("OPTIONS", "/mcp", headers=without_auth()).status_code == 401


def test_right_token_lets_mcp_initialize(client: TestClient):
    response = client.post("/mcp", headers=MCP_HEADERS, json=INITIALIZE)
    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "awaitdecision-mcp"


def test_the_rest_api_needs_no_token(client: TestClient):
    headers = without_auth()
    assert client.get("/api/projects", headers=headers).status_code == 200
    assert client.post("/api/projects", json={"name": "Gamma"}, headers=headers).status_code == 201


def test_host_and_origin_checks_still_apply_to_mcp(client: TestClient):
    assert client.post("/mcp", headers={**MCP_HEADERS, "host": "evil.example"}, json=INITIALIZE).status_code == 400
    cross = {**MCP_HEADERS, "origin": "https://attacker.example"}
    assert client.post("/mcp", headers=cross, json=INITIALIZE).status_code == 403


def test_token_is_created_owner_only_and_kept_across_restarts(tmp_path):
    path = tmp_path / "mcp-token"
    token = load_or_create_token(path)
    assert len(token) == 43  # secrets.token_urlsafe(32)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob("*.tmp"))  # the temporary file is gone
    assert load_or_create_token(path) == token

    # A restart is a new app reading the same file: the same token works, and the file is not rewritten.
    settings = Settings(db_path=tmp_path / "q.db", allowed_hosts=("testserver", "localhost"), token_path=path)
    headers = {**MCP_HEADERS, "authorization": f"Bearer {token}"}
    for _ in range(2):
        with TestClient(create_app(settings, db_url="sqlite://")) as c:
            assert c.post("/mcp", headers=headers, json=INITIALIZE).status_code == 200
    assert path.read_text(encoding="utf-8").strip() == token


def test_looser_permissions_are_tightened(tmp_path):
    path = tmp_path / "mcp-token"
    path.write_text("abc\n", encoding="utf-8")
    path.chmod(0o644)
    assert load_or_create_token(path) == "abc"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_blank_token_file_gets_a_new_token(tmp_path):
    path = tmp_path / "mcp-token"
    path.write_text("   \n", encoding="utf-8")
    token = load_or_create_token(path)
    assert token and token == path.read_text(encoding="utf-8").strip()


def test_regenerate_changes_the_token(tmp_path):
    path = tmp_path / "mcp-token"
    old = load_or_create_token(path)
    new = regenerate_token(path)
    assert new != old
    assert load_or_create_token(path) == new
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not token_matches(f"Bearer {old}", new)


def test_the_old_token_stops_working_after_regenerate(tmp_path):
    path = tmp_path / "mcp-token"
    old = load_or_create_token(path)
    regenerate_token(path)
    settings = Settings(db_path=tmp_path / "q.db", allowed_hosts=("testserver", "localhost"), token_path=path)
    with TestClient(create_app(settings, db_url="sqlite://")) as c:
        stale = {**MCP_HEADERS, "authorization": f"Bearer {old}"}
        assert c.post("/mcp", headers=stale, json=INITIALIZE).status_code == 401


def test_token_matches_only_the_bearer_token():
    assert token_matches("Bearer abc", "abc")
    assert token_matches("bearer abc", "abc")  # the scheme is not case-sensitive
    assert token_matches("Bearer  abc ", "abc")
    assert not token_matches("Bearer abcd", "abc")
    assert not token_matches("Bearer ab", "abc")
    assert not token_matches("Bearer ünïcode", "abc")  # no error for non-ASCII
    assert not token_matches("abc", "abc")
    assert not token_matches(None, "abc")


def test_token_defaults_to_the_database_folder(tmp_path):
    settings = Settings(db_path=tmp_path / "data" / "questions.db")
    assert settings.mcp_token_path == tmp_path / "data" / "mcp-token"
    with TestClient(create_app(settings, db_url="sqlite://")):
        pass
    assert (tmp_path / "data" / "mcp-token").is_file()


def test_token_command_prints_the_configs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AWAITDECISION_DB_PATH", str(tmp_path / "q.db"))
    main(["token"])
    token = (tmp_path / "mcp-token").read_text(encoding="utf-8").strip()
    out = capsys.readouterr().out
    command = f'--header "Authorization: Bearer {token}"'
    assert "claude mcp add --transport http --scope user awaitdecision-mcp http://localhost:8077/mcp " + command in out
    assert f'"Authorization": "Bearer {token}"' in out and '"url": "http://localhost:8077/mcp"' in out
    main(["token"])
    assert capsys.readouterr().out.count(token) == 2  # the same token on the next run


def test_token_command_regenerates(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AWAITDECISION_DB_PATH", str(tmp_path / "q.db"))
    main(["token"])
    old = (tmp_path / "mcp-token").read_text(encoding="utf-8").strip()
    capsys.readouterr()
    main(["token", "--regenerate"])
    new = (tmp_path / "mcp-token").read_text(encoding="utf-8").strip()
    out = capsys.readouterr().out
    assert new != old and new in out and old not in out
    assert "Restart the server" in out
