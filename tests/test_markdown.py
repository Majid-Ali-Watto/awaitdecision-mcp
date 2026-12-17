"""Questions as Markdown, for copying, exports and AI tools."""

from helpers import QUESTION, make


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
