from helpers import QUESTION, ids

SAMPLE = {
    "title": "Username: allow symbols such as '-' and '.'?",
    "context": "Alpha accepts only letters and spaces in a username.",
    "projects": ["Beta", "Alpha"],
    "topics": ["Validation", "Accounts"],
    "examples": [
        {"label": "Alpha accepts", "content": "Jane Doe"},
        {"label": "Alpha refuses", "content": "Jane-Doe."},
    ],
    "asked_to": "Product",
    "priority": "high",
    "source": "claude",
}


def create(client, **overrides):
    response = client.post("/api/questions", json={**SAMPLE, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def test_create_returns_full_question(client):
    q = create(client)
    assert [p["name"] for p in q["projects"]] == ["Alpha", "Beta"]
    assert q["topics"] == ["Accounts", "Validation"]
    assert [e["label"] for e in q["examples"]] == ["Alpha accepts", "Alpha refuses"]
    assert q["hybrid"] is True
    assert q["status"] == "open" and q["done_at"] is None
    assert q["created_at"].endswith("+00:00")


def test_unknown_project_is_refused_and_lists_known_ones(client):
    response = client.post("/api/questions", json={**SAMPLE, "projects": ["Alpah"]})
    assert response.status_code == 422
    assert "Alpah" in response.json()["detail"] and "Beta" in response.json()["detail"]


def test_project_names_and_topics_ignore_case(client):
    first = create(client, projects=["beta"], topics=["validation"])
    second = create(client, projects=["BETA"], topics=["Validation"])
    assert first["projects"][0]["id"] == second["projects"][0]["id"]
    assert client.get("/api/topics").json() == [{"name": "validation", "count": 2}]


def test_search_matches_every_word_across_fields(client):
    username = create(client)
    other = create(client, title="Session timeout", context="", examples=[], topics=["Sessions"], projects=["Alpha"])
    assert ids(client.get("/api/questions", params={"q": "doe."})) == [username["id"]]  # example content
    assert ids(client.get("/api/questions", params={"q": "sessions alpha"})) == [other["id"]]  # topic + project
    assert ids(client.get("/api/questions", params={"q": "doe. session"})) == []
    assert ids(client.get("/api/questions", params={"q": "100%"})) == []  # % is literal, not a wildcard


def test_filters_and_status_counts(client):
    hybrid = create(client)
    single = create(client, projects=["Alpha"], topics=["Sessions"], priority="low", status="discussing")
    beta = client.get("/api/projects").json()[1]
    assert beta["name"] == "Beta" and beta["open_count"] == 1

    assert ids(client.get("/api/questions", params={"hybrid": True})) == [hybrid["id"]]
    assert ids(client.get("/api/questions", params={"project": beta["id"]})) == [hybrid["id"]]
    assert ids(client.get("/api/questions", params={"topic": "sessions"})) == [single["id"]]
    assert ids(client.get("/api/questions", params={"priority": "low"})) == [single["id"]]

    listed = client.get("/api/questions", params={"status": "open"}).json()
    assert [q["id"] for q in listed["items"]] == [hybrid["id"]]
    assert listed["status_counts"] == {"open": 1, "discussing": 1, "done": 0}

    assert client.get("/api/summary").json() == {
        "open_count": 2,
        "total_count": 2,
        "hybrid_open_count": 1,
        "hybrid_total_count": 1,
        "stale_count": 0,
        "overdue_count": 0,
        "decided_count": 0,
        "trash_count": 0,
        "stale_days": 14,
        "kind_counts": {"question": 2, "suggestion": 0, "improvement": 0},
    }


def test_sort_by_priority(client):
    low = create(client, priority="low")
    high = create(client, priority="high")
    normal = create(client, priority="normal")
    assert ids(client.get("/api/questions", params={"sort": "priority"})) == [high["id"], normal["id"], low["id"]]


def test_mark_done_records_time_and_reopen_clears_it(client):
    q = create(client)
    done = client.patch(f"/api/questions/{q['id']}", json={"status": "done", "decision": "Keep letters only."}).json()
    assert done["status"] == "done" and done["done_at"] and done["decision"] == "Keep letters only."
    reopened = client.patch(f"/api/questions/{q['id']}", json={"status": "open"}).json()
    assert reopened["done_at"] is None and reopened["decision"] == "Keep letters only."


def test_patch_changes_only_what_is_sent(client):
    q = create(client)
    updated = client.patch(
        f"/api/questions/{q['id']}",
        json={"examples": [{"label": "", "content": "only one"}], "projects": ["Alpha"], "topics": []},
    ).json()
    assert updated["title"] == q["title"]
    assert updated["examples"] == [{"label": "", "content": "only one"}]
    assert updated["hybrid"] is False and updated["topics"] == []
    assert client.get("/api/topics").json() == []
    assert client.patch(f"/api/questions/{q['id']}", json={"projects": None}).status_code == 422
    assert client.patch(f"/api/questions/{q['id']}", json={"projects": []}).status_code == 422


def test_unknown_fields_are_refused(client):
    assert client.post("/api/questions", json={**SAMPLE, "answer": "x"}).status_code == 422


def test_delete_question_moves_it_to_the_trash(client):
    q = create(client)
    assert client.delete(f"/api/questions/{q['id']}").status_code == 204
    assert client.get(f"/api/questions/{q['id']}").status_code == 404
    assert [x["id"] for x in client.get("/api/trash").json()] == [q["id"]]


def test_project_crud_and_delete_guard(client):
    created = client.post("/api/projects", json={"name": "Integration", "color": "#10b981"})
    assert created.status_code == 201
    assert client.post("/api/projects", json={"name": "integration"}).status_code == 409
    pid = created.json()["id"]

    renamed = client.patch(f"/api/projects/{pid}", json={"name": "Integration service"})
    assert renamed.json()["name"] == "Integration service"

    create(client, projects=["Integration service"])
    refused = client.delete(f"/api/projects/{pid}")
    assert refused.status_code == 409 and "1 question" in refused.json()["detail"]


def test_ui_is_served(client):
    response = client.get("/")
    assert response.status_code == 200 and "AwaitDecision MCP" in response.text


def test_repo_and_branch_are_stored_searchable_and_editable(client):
    q = client.post("/api/questions", json=QUESTION).json()
    assert (q["repo_path"], q["branch"]) == (QUESTION["repo_path"], QUESTION["branch"])
    assert [x["id"] for x in client.get("/api/questions", params={"q": "upload-limits"}).json()["items"]] == [q["id"]]

    patched = client.patch(f"/api/questions/{q['id']}", json={"branch": "release/17"}).json()
    assert patched["branch"] == "release/17" and patched["repo_path"] == QUESTION["repo_path"]
