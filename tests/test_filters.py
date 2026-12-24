"""Due dates, stale and decided questions, asked-to groups, kinds, and similar titles."""

from datetime import date, datetime, timedelta

from helpers import age, ids, make, patch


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


def test_similar_questions_look_past_the_newest_candidates_and_long_titles(client):
    older_match = make(client, "Quokka sync protocol")
    for i in range(305):  # more recent questions than the candidate limit, sharing one word with the query
        make(client, f"Service validation rule number {i}")
    found = client.get("/api/questions/similar", params={"title": "Quokka sync protocol for service"}).json()
    assert older_match["id"] in [x["id"] for x in found]

    # A long title: its shared words come last in the alphabet, past the first words that were compared.
    alphabet_first = (
        "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa "
    )
    rare = make(client, "Yankee zulu review")
    long_title = alphabet_first + "quebec romeo sierra tango uniform victor whiskey yankee zulu"
    found = client.get("/api/questions/similar", params={"title": long_title}).json()
    assert rare["id"] in [x["id"] for x in found]
