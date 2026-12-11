def make(client, title, **extra):
    body = {"title": title, "projects": ["Alpha"], **extra}
    response = client.post("/api/questions", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_bulk_update_changes_status_priority_and_topics(client):
    a = make(client, "A", topics=["Validation", "Old"])
    b = make(client, "B", status="done", topics=["old"])
    response = client.post(
        "/api/questions/bulk/update",
        json={
            "ids": [b["id"], a["id"]],
            "status": "done",
            "priority": "high",
            "add_topics": ["Limits"],
            "remove_topics": ["OLD"],
        },
    )
    assert response.status_code == 200, response.text
    out = response.json()
    assert [q["id"] for q in out] == [b["id"], a["id"]]
    assert all(q["status"] == "done" and q["priority"] == "high" for q in out)
    assert out[1]["topics"] == ["Limits", "Validation"] and out[0]["topics"] == ["Limits"]
    assert out[1]["done_at"] and out[0]["done_at"] == b["done_at"]  # b was already done: its done time is kept


def test_bulk_update_leaves_untouched_questions_alone(client):
    a = make(client, "A", priority="high")
    out = client.post("/api/questions/bulk/update", json={"ids": [a["id"]], "priority": "high"}).json()
    assert out[0]["updated_at"] == a["updated_at"]


def test_bulk_update_is_all_or_nothing(client):
    a = make(client, "A")
    response = client.post("/api/questions/bulk/update", json={"ids": [a["id"], 998, 999], "status": "done"})
    assert response.status_code == 404 and "998, 999" in response.json()["detail"]
    assert client.get(f"/api/questions/{a['id']}").json()["status"] == "open"

    assert client.post("/api/questions/bulk/update", json={"ids": [a["id"]]}).status_code == 422
    assert client.post("/api/questions/bulk/update", json={"ids": [], "status": "done"}).status_code == 422


def test_bulk_delete(client):
    a, b, c = (make(client, t) for t in "ABC")
    assert client.post("/api/questions/bulk/delete", json={"ids": [a["id"], 999]}).status_code == 404
    assert client.post("/api/questions/bulk/delete", json={"ids": [a["id"], c["id"]]}).status_code == 204
    assert [q["id"] for q in client.get("/api/questions").json()["items"]] == [b["id"]]


def test_export_one_question_is_its_markdown(client):
    a = make(client, "Username: which symbols?")
    response = client.get("/api/export/markdown", params={"ids": [a["id"]]})
    assert response.text == client.get(f"/api/questions/{a['id']}/markdown").text
    assert response.headers["content-disposition"] == (
        f'attachment; filename="question-{a["id"]}-username-which-symbols.md"'
    )
    arabic = make(client, "اسم المستخدم")
    disposition = client.get("/api/export/markdown", params={"ids": [arabic["id"]]}).headers["content-disposition"]
    assert disposition == f'attachment; filename="question-{arabic["id"]}.md"'


def test_export_several_keeps_the_order_asked(client):
    a, b = make(client, "First"), make(client, "Second", priority="high")
    response = client.get("/api/export/markdown", params={"ids": [b["id"], a["id"]]})
    text = response.text
    assert text.startswith("# Open questions\n\n2 questions, exported ")
    assert f"- #{b['id']} Second (Open, High priority)\n- #{a['id']} First" in text
    assert text.index(f"## #{b['id']} Second") < text.index(f"## #{a['id']} First")
    assert response.headers["content-disposition"].startswith('attachment; filename="open-questions-')
    assert client.get("/api/export/markdown").status_code == 422
    assert client.get("/api/export/markdown", params={"ids": [999]}).status_code == 404
