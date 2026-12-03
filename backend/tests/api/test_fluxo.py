import io

import pytest


@pytest.mark.parametrize(
    "filename,mime_type",
    [
        ("foto.png", "image/png"),
        ("foto.jpg", "image/jpeg"),
        ("foto.jpeg", "image/jpeg"),
        ("foto.gif", "image/gif"),
        ("foto.webp", "image/webp"),
    ],
)
def test_upload_list_and_delete(client, filename, mime_type):
    files = {"file": (filename, io.BytesIO(b"conteudo ficticio"), mime_type)}

    created = client.post("/images/", files=files)
    assert created.status_code == 201
    image_id = created.json()["id"]

    listed = client.get("/images/").json()
    assert [(i["id"], i["filename"], i["mime_type"]) for i in listed] == [
        (image_id, filename, mime_type)
    ]
    assert listed[0]["url"]

    assert client.delete(f"/images/{image_id}").status_code == 204
    assert client.get("/images/").json() == []
    assert client.get(f"/images/{image_id}").status_code == 404
