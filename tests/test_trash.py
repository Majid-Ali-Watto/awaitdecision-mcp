"""Deleting moves questions to the trash, where they can be restored or purged."""

from datetime import datetime

from awaitdecision_mcp.services.questions import purge_old_trash
from helpers import age, make


def test_trash_hides_restores_and_purges(client):
    a, b = make(client, "A", topics=["Gone"]), make(client, "B")
    assert client.post("/api/questions/bulk/delete", json={"ids": [a["id"], b["id"]]}).status_code == 204
    assert client.get("/api/questions").json()["total"] == 0
    assert client.get("/api/topics").json() == []
    assert client.get("/api/summary").json()["trash_count"] == 2
    assert client.get("/api/projects").json()[0]["total_count"] == 0
    assert client.patch(f"/api/questions/{a['id']}", json={"title": "x"}).status_code == 404

    restored = client.post("/api/trash/restore", json={"ids": [a["id"]]})
    assert [q["id"] for q in restored.json()] == [a["id"]]
    assert client.post("/api/trash/restore", json={"ids": [a["id"]]}).status_code == 404  # not in the trash
    assert [h["field"] for h in client.get(f"/api/questions/{a['id']}/history").json()][-2:] == ["trash", "trash"]

    assert client.post("/api/trash/purge", json={"ids": [a["id"]]}).status_code == 404  # live, not purged
    assert client.post("/api/trash/purge", json={"ids": [b["id"]]}).status_code == 204
    assert client.get("/api/trash").json() == []
    assert client.post("/api/trash/restore", json={"ids": [b["id"]]}).status_code == 404


def test_project_with_questions_in_the_trash_cannot_be_deleted(client):
    pid = client.post("/api/projects", json={"name": "Integration"}).json()["id"]
    q = make(client, projects=["Integration"])
    client.delete(f"/api/questions/{q['id']}")
    refused = client.delete(f"/api/projects/{pid}")
    assert refused.status_code == 409 and "in the trash" in refused.json()["detail"]
    assert client.delete("/api/trash").status_code == 204
    assert client.delete(f"/api/projects/{pid}").status_code == 204


def test_old_trash_is_purged(client):
    old, recent = make(client, "Old"), make(client, "Recent")
    client.post("/api/questions/bulk/delete", json={"ids": [old["id"], recent["id"]]})
    age(client, old["id"], deleted_at=datetime(2020, 1, 1))
    with client.app.state.sessions() as session:
        assert purge_old_trash(session) == 1
    assert [x["id"] for x in client.get("/api/trash").json()] == [recent["id"]]
