"""History, notes, links, relations, due dates, stale questions, similar titles, trash, attachments and backups."""

import os
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import update

from open_questions.config import BACKUP_KEEP as AUTO_KEEP
from open_questions.main import create_app
from open_questions.models import Question
from open_questions.services.backup import auto_backup
from open_questions.services.questions import purge_old_trash

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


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


# --- history -------------------------------------------------------------------------------------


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


# --- notes and links -----------------------------------------------------------------------------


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


def test_links_accept_only_web_urls(client):
    q = make(client, links=[{"label": "TICKET-123", "url": "https://tracker.example.com/browse/TICKET-123"}])
    assert q["links"] == [{"label": "TICKET-123", "url": "https://tracker.example.com/browse/TICKET-123"}]
    assert ids(client.get("/api/questions", params={"q": "TICKET-123"})) == [q["id"]]
    for bad in ("javascript:alert(1)", "data:text/html,x", "ftp://x", "https://has space"):
        response = client.patch(f"/api/questions/{q['id']}", json={"links": [{"url": bad}]})
        assert response.status_code == 422, bad
    assert patch(client, q, links=[])["links"] == []


# --- relations -----------------------------------------------------------------------------------


def test_blocked_by_and_duplicate_of(client):
    first, second, third = make(client, "First"), make(client, "Second"), make(client, "Third")
    q = patch(client, third, blocked_by=[second["id"], first["id"]], duplicate_of=first["id"])
    assert [b["id"] for b in q["blocked_by"]] == [first["id"], second["id"]]
    assert q["blocked"] is True and q["duplicate_of"]["id"] == first["id"]

    original = client.get(f"/api/questions/{first['id']}").json()
    assert [x["id"] for x in original["blocks"]] == [third["id"]]
    assert [x["id"] for x in original["duplicates"]] == [third["id"]]

    patch(client, first, status="done")
    patch(client, second, status="done")
    assert client.get(f"/api/questions/{third['id']}").json()["blocked"] is False
    assert patch(client, third, duplicate_of=None)["duplicate_of"] is None


def test_relations_refuse_self_unknown_and_cycles(client):
    a, b, c = make(client, "A"), make(client, "B"), make(client, "C")
    assert client.patch(f"/api/questions/{a['id']}", json={"blocked_by": [a["id"]]}).status_code == 422
    assert client.patch(f"/api/questions/{a['id']}", json={"duplicate_of": a["id"]}).status_code == 422
    unknown = client.patch(f"/api/questions/{a['id']}", json={"blocked_by": [999]})
    assert unknown.status_code == 422 and "#999" in unknown.json()["detail"]

    patch(client, b, blocked_by=[a["id"]])
    patch(client, c, blocked_by=[b["id"]])
    cycle = client.patch(f"/api/questions/{a['id']}", json={"blocked_by": [c["id"]]})
    assert cycle.status_code == 422 and "itself" in cycle.json()["detail"]


def test_a_trashed_question_drops_out_of_relations(client):
    a, b = make(client, "A"), make(client, "B")
    patch(client, b, blocked_by=[a["id"]])
    client.delete(f"/api/questions/{a['id']}")
    assert client.get(f"/api/questions/{b['id']}").json()["blocked_by"] == []
    client.post("/api/trash/restore", json={"ids": [a["id"]]})
    assert [x["id"] for x in client.get(f"/api/questions/{b['id']}").json()["blocked_by"]] == [a["id"]]

    patch(client, b, duplicate_of=a["id"])
    client.delete(f"/api/questions/{a['id']}")
    assert client.post("/api/trash/purge", json={"ids": [a["id"]]}).status_code == 204
    b = client.get(f"/api/questions/{b['id']}").json()
    assert (b["blocked_by"], b["duplicate_of"]) == ([], None)


# --- due dates, stale questions, people and decisions ---------------------------------------------


def test_due_dates_overdue_and_sort(client):
    yesterday, later = date.today() - timedelta(days=1), date.today() + timedelta(days=7)
    late = make(client, "Late", due_date=yesterday.isoformat())
    soon = make(client, "Soon", due_date=later.isoformat())
    undated = make(client, "Undated")
    assert late["overdue"] is True and soon["overdue"] is False

    assert ids(client.get("/api/questions", params={"overdue": True})) == [late["id"]]
    assert ids(client.get("/api/questions", params={"sort": "due"})) == [late["id"], soon["id"], undated["id"]]
    assert client.get("/api/summary").json()["overdue_count"] == 1

    patch(client, late, status="done")
    assert ids(client.get("/api/questions", params={"overdue": True})) == []
    assert patch(client, soon, due_date=None)["due_date"] is None


def test_stale_questions(client):
    old, fresh, done = make(client, "Old"), make(client, "Fresh"), make(client, "Done", status="done")
    long_ago = datetime(2020, 1, 1)
    age(client, old["id"], updated_at=long_ago)
    age(client, done["id"], updated_at=long_ago)
    assert ids(client.get("/api/questions", params={"stale": True})) == [old["id"]]
    assert client.get(f"/api/questions/{old['id']}").json()["stale"] is True
    assert client.get(f"/api/questions/{fresh['id']}").json()["stale"] is False
    assert client.get("/api/summary").json()["stale_count"] == 1


def test_asked_to_groups_without_case_and_filters(client):
    a = make(client, "A", asked_to="Product")
    make(client, "B", asked_to="product", status="done")
    make(client, "C", asked_to="Platform team")
    assert client.get("/api/asked-to").json() == [
        {"name": "Platform team", "open_count": 1, "total_count": 1},
        {"name": "Product", "open_count": 1, "total_count": 2},
    ]
    assert ids(client.get("/api/questions", params={"asked_to": "PRODUCT", "status": "open"})) == [a["id"]]


def test_decided_filter(client):
    decided = make(client, "A", decision="Yes.", status="done")
    make(client, "B")
    assert ids(client.get("/api/questions", params={"decided": True})) == [decided["id"]]
    assert client.get("/api/summary").json()["decided_count"] == 1


# --- similar titles ------------------------------------------------------------------------------


def test_similar_questions_rank_by_shared_words(client):
    username = make(client, "Can a username contain symbols such as '-' and '.'?", decision="Letters only.")
    make(client, "Upload size limits for Alpha")
    loose = make(client, "Username symbols on the profile page")
    found = client.get("/api/questions/similar", params={"title": "Which symbols can a username contain?"})
    assert [(x["id"], x["decision"]) for x in found.json()][:1] == [(username["id"], "Letters only.")]
    assert loose["id"] in [x["id"] for x in found.json()]

    excluded = client.get(
        "/api/questions/similar", params={"title": username["title"], "exclude": username["id"]}
    ).json()
    assert username["id"] not in [x["id"] for x in excluded]
    assert client.get("/api/questions/similar", params={"title": "the and of"}).json() == []


# --- trash ---------------------------------------------------------------------------------------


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


# --- attachments ---------------------------------------------------------------------------------


def upload(client, q, data=PNG, content_type="image/png", filename="shot.png"):
    return client.post(
        f"/api/questions/{q['id']}/attachments",
        params={"filename": filename},
        content=data,
        headers={"content-type": content_type},
    )


def test_attachments_upload_serve_and_delete(client):
    q = make(client)
    response = upload(client, q, filename="../../etc/alpha\nrefuses.png")
    assert response.status_code == 201, response.text
    attachment = response.json()
    assert attachment["filename"] == "alpharefuses.png" and attachment["size"] == len(PNG)

    served = client.get(f"/api/attachments/{attachment['id']}")
    assert served.content == PNG and served.headers["content-type"] == "image/png"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert [a["id"] for a in client.get(f"/api/questions/{q['id']}").json()["attachments"]] == [attachment["id"]]
    assert "### Screenshots" in client.get(f"/api/questions/{q['id']}/markdown").text

    assert client.delete(f"/api/attachments/{attachment['id']}").status_code == 204
    assert client.get(f"/api/attachments/{attachment['id']}").status_code == 404
    history = [(h["field"], h["old"], h["new"]) for h in client.get(f"/api/questions/{q['id']}/history").json()]
    assert history[-2:] == [("attachments", "", "alpharefuses.png"), ("attachments", "alpharefuses.png", "")]


def test_attachments_refuse_other_types_fakes_and_large_files(client):
    q = make(client)
    assert upload(client, q, b"<svg onload=alert(1)>", "image/svg+xml").status_code == 415
    assert upload(client, q, b"<html>not a png</html>", "image/png").status_code == 415
    assert upload(client, q, PNG + b"\x00" * (5 * 1024 * 1024)).status_code == 413
    assert client.get(f"/api/questions/{q['id']}").json()["attachments"] == []


def test_attachments_of_a_trashed_question_are_hidden(client):
    q = make(client)
    attachment = upload(client, q).json()
    client.delete(f"/api/questions/{q['id']}")
    assert client.get(f"/api/attachments/{attachment['id']}").status_code == 404


# --- markdown ------------------------------------------------------------------------------------


def test_markdown_shows_due_date_links_and_relations(client):
    first = make(client, "First")
    q = make(
        client,
        "Second",
        due_date="2026-01-31",
        links=[{"label": "PR", "url": "https://git.example.com/pr/7"}],
        blocked_by=[first["id"]],
    )
    text = client.get(f"/api/questions/{q['id']}/markdown").text
    assert "**Due:** 2026-01-31" in text
    assert "- [PR](https://git.example.com/pr/7)" in text
    assert f"**Blocked by:** #{first['id']} First (Open)" in text


# --- backups -------------------------------------------------------------------------------------


def test_startup_backs_up_the_database_and_keeps_the_newest(tmp_path, settings):
    db = tmp_path / "questions.db"
    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")) as client:
        client.post("/api/projects", json={"name": "Alpha"})
    backups = tmp_path / "backups"
    assert not backups.exists()  # the database was empty when the app started

    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")):
        pass
    assert len(list(backups.glob("auto-*.db"))) == 1
    with TestClient(create_app(settings, db_url=f"sqlite:///{db}")):
        pass
    assert len(list(backups.glob("auto-*.db"))) == 1  # restarted within the hour: no second copy

    (backups / "questions-20200101-000000.db").write_bytes(b"manual")
    start = datetime(2030, 1, 1)
    for hour in range(AUTO_KEEP + 3):
        made = auto_backup(db, start + timedelta(hours=hour))
        moment = (start + timedelta(hours=hour)).timestamp()
        os.utime(made, (moment, moment))
    assert len(list(backups.glob("auto-*.db"))) == AUTO_KEEP
    assert (backups / "questions-20200101-000000.db").exists()  # manual copies are never removed


# --- kinds: questions, suggestions and improvements -------------------------------------------------


def test_kinds_have_their_own_sections(client):
    question = make(client, "Which rule wins?")
    suggestion = make(client, "Cache the project list", kind="suggestion")
    improvement = make(client, "Faster search", kind="improvement", status="done")
    assert question["kind"] == "question"

    assert ids(client.get("/api/questions", params={"kind": "suggestion"})) == [suggestion["id"]]
    assert ids(client.get("/api/questions", params={"kind": "improvement"})) == [improvement["id"]]
    assert client.get("/api/questions", params={"kind": "idea"}).status_code == 422

    counts = client.get("/api/summary", params={"kind": "suggestion"}).json()
    assert counts["open_count"] == 1 and counts["total_count"] == 1
    assert counts["kind_counts"] == {"question": 1, "suggestion": 1, "improvement": 0}

    moved = patch(client, suggestion, kind="improvement")
    assert moved["kind"] == "improvement"
    assert client.patch(f"/api/questions/{question['id']}", json={"kind": None}).status_code == 422
    history = client.get(f"/api/questions/{suggestion['id']}/history").json()
    assert (history[-1]["field"], history[-1]["old"], history[-1]["new"]) == ("kind", "suggestion", "improvement")
    assert "**Type:** Improvement" in client.get(f"/api/questions/{suggestion['id']}/markdown").text
