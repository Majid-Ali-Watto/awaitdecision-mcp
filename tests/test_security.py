"""The protections for an app without a login, and the query count of the question list."""

from fastapi.testclient import TestClient
from sqlalchemy import event

from awaitdecision_mcp.config import JSON_MAX_BYTES
from awaitdecision_mcp.security import host_name


def test_unknown_hosts_are_refused(client: TestClient):
    """A page on another domain that resolves to 127.0.0.1 (DNS rebinding) gets nothing."""
    response = client.get("/api/projects", headers={"host": "attacker.example"})
    assert response.status_code == 400
    assert client.get("/api/projects", headers={"host": "localhost:8077"}).status_code == 200


def test_host_names_keep_ipv6_brackets():
    assert host_name("[::1]:8077") == "[::1]"
    assert host_name("LocalHost:8077") == "localhost"
    assert host_name("127.0.0.1") == "127.0.0.1"


def test_cross_origin_changes_are_refused(client: TestClient):
    body = {"name": "Gamma"}
    refused = client.post("/api/projects", json=body, headers={"origin": "https://attacker.example"})
    assert refused.status_code == 403
    assert client.post("/api/projects", json=body, headers={"origin": "null"}).status_code == 403
    # Another app on the same machine (another port) is another origin.
    assert client.post("/api/projects", json=body, headers={"origin": "http://testserver:3000"}).status_code == 403
    assert client.post("/api/projects", json=body, headers={"sec-fetch-site": "same-site"}).status_code == 403
    assert client.post("/api/projects", json=body, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/projects", json=body, headers={"origin": "http://testserver"}).status_code == 201
    # Reading is allowed from anywhere the browser permits; the browser keeps the answer from other origins.
    assert client.get("/api/projects", headers={"origin": "https://attacker.example"}).status_code == 200


def test_large_bodies_are_refused(client: TestClient):
    big = b"x" * (JSON_MAX_BYTES + 1)
    response = client.post("/api/projects", content=big, headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_malformed_content_length_is_a_bad_request(client: TestClient):
    response = client.post(
        "/api/projects", content=b"{}", headers={"content-type": "application/json", "content-length": "abc"}
    )
    assert response.status_code == 400


def test_security_headers(client: TestClient):
    page = client.get("/")
    csp = page.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    # The API docs load their scripts from a CDN, so they get no CSP.
    assert "content-security-policy" not in client.get("/docs").headers


def test_the_ui_has_no_inline_script(client: TestClient):
    """The CSP allows only the app's own script files, so an inline script would not run."""
    html = client.get("/").text
    assert "<script>" not in html and "onclick=" not in html


def test_large_responses_are_compressed(client: TestClient):
    response = client.get("/js/app.js", headers={"accept-encoding": "gzip"})
    assert response.headers["content-encoding"] == "gzip"


def test_listing_questions_takes_the_same_queries_for_any_number(client: TestClient):
    """Related questions are read in one query per kind of relation, not one per question."""

    def queries_for_list() -> int:
        engine = client.app.state.sessions.kw["bind"]
        count = 0

        def count_query(*_args) -> None:
            nonlocal count
            count += 1

        event.listen(engine, "before_cursor_execute", count_query)
        try:
            assert client.get("/api/questions").status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", count_query)
        return count

    first = client.post("/api/questions", json={"title": "First", "projects": ["Alpha"]}).json()
    one = queries_for_list()
    for i in range(10):
        client.post(
            "/api/questions", json={"title": f"Q{i}", "projects": ["Alpha", "Beta"], "blocked_by": [first["id"]]}
        )
    assert queries_for_list() == one


def test_ui_files_are_revalidated_after_an_upgrade(client):
    first = client.get("/css/base.css")
    assert first.headers["cache-control"] == "no-cache"
    again = client.get("/css/base.css", headers={"If-None-Match": first.headers["etag"]})
    assert (again.status_code, again.headers["cache-control"]) == (304, "no-cache")
