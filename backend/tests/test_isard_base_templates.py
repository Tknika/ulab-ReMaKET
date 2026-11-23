"""Script de plantillas base (isard_base_templates.py) contra un IsardVDI simulado."""

import json

import httpx
import pytest

import isard_base_templates as base

CAT = "cat-remaket"


class FakeAdminIsard:
    """Descargas, plantillas y permisos, como los ve un administrador de IsardVDI."""

    def __init__(self) -> None:
        self.downloads = {
            "d-ubuntu": {"id": "d-ubuntu", "name": "Ubuntu Desktop 26.04 LTS - GNOME", "status": "Available"},
            "d-test": {"id": "d-test", "name": "IsardVDI test desktop", "status": "Stopped"},
        }
        self.templates: dict[str, dict] = {}
        self.allowed: dict[str, dict] = {}
        self.writes: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.content and method != "GET" and "login" not in path else None
        if path == "/authentication/login":
            return httpx.Response(200, text='"token-admin"')
        if path == "/api/v4/admin/items/downloads/domains":
            for d in self.downloads.values():  # cada consulta avanza la descarga
                if d["status"] == "Downloading":
                    d["status"] = "Stopped"
            return httpx.Response(200, json=list(self.downloads.values()))
        if method == "POST" and path.startswith("/api/v4/admin/item/downloads/download/domains/"):
            self.writes.append("download")
            self.downloads[path.rsplit("/", 1)[1]]["status"] = "Downloading"
            return httpx.Response(200, json={})
        if path == "/api/v4/admin/items/templates":
            return httpx.Response(200, json=list(self.templates.values()))
        if method == "POST" and path == "/api/v4/item/template":
            self.writes.append("template")
            tid = f"t-{body['desktop_id']}"
            self.templates[tid] = {"id": tid, "name": body["name"], "user": "admin", "category": "default"}
            self.allowed[tid] = {"roles": False, "categories": False, "groups": False, "users": False}
            return httpx.Response(200, json={"id": tid})
        if path == "/api/v4/item/allowed/table/domains":
            # Como IsardVDI: lo compartido se devuelve como fichas, no como ids.
            current = {
                k: [{"id": i, "name": f"nombre-{i}"} for i in v] if isinstance(v, list) else v
                for k, v in self.allowed[body["id"]].items()
            }
            return httpx.Response(200, json=current)
        if path == "/api/v4/item/allowed/update/domains":
            self.writes.append("share")
            for value in body["allowed"].values():  # IsardVDI rompe si recibe fichas
                assert not (isinstance(value, list) and any(isinstance(v, dict) for v in value))
            self.allowed[body["id"]] = body["allowed"]
            return httpx.Response(204)
        return httpx.Response(404, json={"description_code": "not_found"})


@pytest.fixture()
def fake() -> FakeAdminIsard:
    return FakeAdminIsard()


@pytest.fixture()
def admin(fake) -> base.IsardAdmin:
    client = base.IsardAdmin("https://isard.test", True, transport=httpx.MockTransport(fake))
    client.login("admin", "secreta")
    return client


def ensure(admin, name):
    return base.ensure_base_template(admin, name, CAT, poll=0, log=lambda *_: None)


def test_descarga_convierte_en_plantilla_y_comparte(admin, fake) -> None:
    template_id = ensure(admin, "Ubuntu Desktop 26.04 LTS - GNOME")
    assert fake.writes == ["download", "template", "share"]
    assert fake.templates[template_id]["name"] == "Ubuntu Desktop 26.04 LTS - GNOME"
    assert fake.allowed[template_id]["categories"] == [CAT]


def test_repetirlo_no_cambia_nada(admin, fake) -> None:
    ensure(admin, "IsardVDI test desktop")
    fake.writes.clear()
    ensure(admin, "IsardVDI test desktop")
    assert fake.writes == []


def test_respeta_lo_que_ya_estaba_compartido(admin, fake) -> None:
    template_id = ensure(admin, "IsardVDI test desktop")
    fake.allowed[template_id]["categories"] = ["otra"]
    ensure(admin, "IsardVDI test desktop")
    assert fake.allowed[template_id]["categories"] == ["otra", CAT]


def test_compartida_con_todas_las_categorias_no_se_toca(admin, fake) -> None:
    template_id = ensure(admin, "IsardVDI test desktop")
    fake.allowed[template_id]["categories"] = []  # [] = todas
    fake.writes.clear()
    ensure(admin, "IsardVDI test desktop")
    assert fake.writes == []


def test_una_descarga_que_no_existe(admin) -> None:
    with pytest.raises(base.BaseTemplateError, match="--list"):
        ensure(admin, "Windows 95")


def test_login_rechazado() -> None:
    client = base.IsardAdmin(
        "https://isard.test", True, transport=httpx.MockTransport(lambda r: httpx.Response(401))
    )
    with pytest.raises(base.BaseTemplateError, match="login"):
        client.login("admin", "mal")
