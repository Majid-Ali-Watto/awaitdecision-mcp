"""Links, and the relations between questions: blocked by and duplicate of."""

from helpers import ids, make, patch


def test_links_accept_only_web_urls(client):
    q = make(client, links=[{"label": "TICKET-123", "url": "https://tracker.example.com/browse/TICKET-123"}])
    assert q["links"] == [{"label": "TICKET-123", "url": "https://tracker.example.com/browse/TICKET-123"}]
    assert ids(client.get("/api/questions", params={"q": "TICKET-123"})) == [q["id"]]
    for bad in ("javascript:alert(1)", "data:text/html,x", "ftp://x", "https://has space"):
        response = client.patch(f"/api/questions/{q['id']}", json={"links": [{"url": bad}]})
        assert response.status_code == 422, bad
    assert patch(client, q, links=[])["links"] == []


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
