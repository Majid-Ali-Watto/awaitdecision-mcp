"""Images attached to a question."""

from helpers import PNG, make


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
