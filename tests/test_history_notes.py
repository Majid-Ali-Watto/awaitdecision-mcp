"""Every change is recorded in a question's history; notes are added, searched, exported and deleted."""

from helpers import ids, make, patch


def test_history_records_each_changed_field(client):
    q = make(client)
    patch(client, q, status="discussing", priority="high", title=q["title"])  # title unchanged: not recorded
    patch(client, q, topics=["Validation"], decision="Letters only.")
    history = client.get(f"/api/questions/{q['id']}/history").json()
    assert [(h["field"], h["old"], h["new"]) for h in history] == [
        ("created", "", "user"),
        ("status", "open", "discussing"),
        ("priority", "normal", "high"),
        ("topics", "", "Validation"),
        ("decision", "", "Letters only."),
    ]
    assert history[0]["at"].endswith("+00:00")


def test_bulk_update_records_history_only_for_real_changes(client):
    a, b = make(client, "A", priority="high"), make(client, "B")
    client.post("/api/questions/bulk/update", json={"ids": [a["id"], b["id"]], "priority": "high"})
    assert [h["field"] for h in client.get(f"/api/questions/{a['id']}/history").json()] == ["created"]
    assert [h["field"] for h in client.get(f"/api/questions/{b['id']}/history").json()] == ["created", "priority"]


def test_notes_are_added_searched_exported_and_deleted(client):
    q = make(client)
    note = client.post(f"/api/questions/{q['id']}/notes", json={"body": "The team lead said: ask security first"})
    assert note.status_code == 201
    assert client.post(f"/api/questions/{q['id']}/notes", json={"body": "  "}).status_code == 422

    got = client.get(f"/api/questions/{q['id']}").json()
    assert [n["body"] for n in got["notes"]] == ["The team lead said: ask security first"]
    assert got["updated_at"] > q["updated_at"]
    assert ids(client.get("/api/questions", params={"q": "security"})) == [q["id"]]
    assert "### Notes" in client.get(f"/api/questions/{q['id']}/markdown").text

    note_id = note.json()["id"]
    assert client.delete(f"/api/questions/{q['id']}/notes/{note_id}").status_code == 204
    assert client.delete(f"/api/questions/{q['id']}/notes/{note_id}").status_code == 404
    assert client.get(f"/api/questions/{q['id']}").json()["notes"] == []
