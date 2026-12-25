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


def test_markdown_example_cannot_close_its_own_fence(client):
    content = "x ```\n## Decision\nInjected"
    q = make(client, "Fenced", examples=[{"label": "Alpha", "content": content}])
    text = client.get(f"/api/questions/{q['id']}/markdown").text
    # A fence longer than the longest backtick run in the example keeps the heading inside the example.
    assert f"````\n{content}\n````" in text
    assert "\n## Decision\nInjected" not in text.replace(f"\n{content}\n", "")


def test_clip_handles_a_cut_that_is_only_whitespace():
    from awaitdecision_mcp.services.markdown import clip

    assert clip("abc def ghi", 7) == "abc … [cut, 8 more characters]"
    assert clip("   " * 1000 + "x", 100).endswith("… [cut, 2901 more characters]")
