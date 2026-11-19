"""Maquetas y ficheros: alta multidioma, subida a Garage y descarga por nginx."""

import httpx

from conftest import BASE_URL, TINY_PNG, Api, World, expect


def _upload(api: Api, name: str, content: bytes, content_type: str) -> httpx.Response:
    return api.post("/files/upload", files={"file": (name, content, content_type)})


def test_uploaded_file_is_served_back_through_nginx(world: World) -> None:
    teacher = world.teacher(world.center())

    url = expect(_upload(teacher.api, "foto.png", TINY_PNG, "image/png"), 200)["url"]

    # La API devuelve una URL absoluta construida con el host interno; el
    # frontend se queda con la ruta (/files/...) y la sirve desde su origen.
    path = httpx.URL(url).path
    assert path.startswith("/files/")
    downloaded = httpx.get(f"{BASE_URL}{path}", timeout=10)
    assert downloaded.status_code == 200
    assert downloaded.content == TINY_PNG
    assert downloaded.headers["content-type"].startswith("image/png")


def test_disallowed_file_type_is_rejected(world: World) -> None:
    teacher = world.teacher(world.center())
    response = _upload(
        teacher.api, "script.sh", b"#!/bin/sh\necho hola\n", "text/x-shellscript"
    )
    assert response.status_code == 415


def test_upload_requires_authentication(anonymous: Api) -> None:
    response = _upload(anonymous, "foto.png", TINY_PNG, "image/png")
    assert response.status_code == 401


def test_teacher_creates_multilingual_mockup_with_image(world: World) -> None:
    center = world.center()
    teacher = world.teacher(center)
    url = expect(_upload(teacher.api, "foto.png", TINY_PNG, "image/png"), 200)["url"]
    image_path = httpx.URL(url).path

    mockup = world.mockup(
        teacher, images=[{"url": image_path, "alt_text": "Vista frontal"}]
    )

    assert mockup["training_center_id"] == center
    assert {t["language"] for t in mockup["translations"]} == {"EU", "ES", "EN"}
    assert [img["url"] for img in mockup["images"]] == [image_path]

    detail = expect(teacher.api.get(f"/mockups/manage/{mockup['id']}"), 200)
    assert detail["slug"] == mockup["slug"]


def test_only_published_mockups_are_public(world: World, anonymous: Api) -> None:
    teacher = world.teacher(world.center())
    published = world.mockup(teacher, published=True)
    draft = world.mockup(teacher, published=False)

    public_slugs = {m["slug"] for m in expect(anonymous.get("/mockups/public"), 200)}
    assert published["slug"] in public_slugs
    assert draft["slug"] not in public_slugs

    expect(anonymous.get(f"/mockups/public/{published['slug']}"), 200)
    assert anonymous.get(f"/mockups/public/{draft['slug']}").status_code == 404
