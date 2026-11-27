"""Tests del cliente de IsardVDI contra un servidor simulado (sin red)."""

import base64
import json

import httpx
import pytest

from app.integrations.isard import (
    IsardAuthError,
    IsardClient,
    IsardConflict,
    IsardNotFound,
    IsardRequestError,
    IsardSettings,
    IsardUnavailable,
)
from app.integrations.isard import client as client_module

NOW = 1_800_000_000.0


def _jwt(exp: float, user_id: str | None = "svc-user") -> str:
    def b64(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    data = {"user_id": user_id} if user_id else {}
    return f"{b64({'alg': 'HS256'})}.{b64({'exp': exp, 'data': data})}.firma"


def _settings(**overrides) -> IsardSettings:
    values = {
        "base_url": "https://isard.test",
        "username": "remaket-service",
        "password": "s3cret",
        "public_url": "https://vdi.example.org",
    }
    values.update(overrides)
    return IsardSettings(**values)


class FakeIsard:
    """Servidor IsardVDI mínimo que registra las peticiones recibidas."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.login_count = 0
        self.token_ttl = 300
        self.routes: dict[tuple[str, str], httpx.Response | callable] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/authentication/login":
            self.login_count += 1
            return httpx.Response(200, text=f'"{_jwt(NOW + self.token_ttl)}"')
        route = self.routes.get((request.method, request.url.path))
        if route is None:
            return httpx.Response(404, json={"description_code": "not_found"})
        return route(request) if callable(route) else route

    def calls(self, method: str, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == method and r.url.path == path]


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module, "_now", lambda: NOW)


@pytest.fixture()
def fake() -> FakeIsard:
    return FakeIsard()


def _client(fake: FakeIsard, **overrides) -> IsardClient:
    return IsardClient(_settings(**overrides), transport=httpx.MockTransport(fake))


class TestAuthentication:
    def test_login_envia_formulario_y_proveedor(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/items/deployments")] = httpx.Response(
            200, json={"deployments": []}
        )
        _client(fake).find_deployment_id("x")

        login = fake.calls("POST", "/authentication/login")[0]
        assert login.url.params["provider"] == "form"
        assert login.url.params["category_id"] == "default"
        body = login.read().decode()
        assert 'name="username"' in body and "remaket-service" in body
        assert 'name="password"' in body and "s3cret" in body
        assert login.headers["content-type"].startswith("multipart/form-data")

    def test_el_token_se_reutiliza_y_se_envia_como_bearer(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/items/deployments")] = httpx.Response(
            200, json={"deployments": []}
        )
        isard = _client(fake)
        isard.find_deployment_id("a")
        isard.find_deployment_id("b")

        assert fake.login_count == 1
        auth = fake.calls("GET", "/api/v4/items/deployments")[0].headers["authorization"]
        assert auth.startswith("Bearer ey")

    def test_el_token_se_renueva_antes_de_caducar(
        self, fake: FakeIsard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake.routes[("GET", "/api/v4/items/deployments")] = httpx.Response(
            200, json={"deployments": []}
        )
        isard = _client(fake)
        isard.find_deployment_id("a")
        # A 5 s de caducar queda dentro del margen de renovación
        monkeypatch.setattr(client_module, "_now", lambda: NOW + 295)
        isard.find_deployment_id("b")
        assert fake.login_count == 2

    def test_un_401_provoca_un_nuevo_login_y_un_reintento(self, fake: FakeIsard) -> None:
        responses = iter(
            [httpx.Response(401), httpx.Response(200, json={"deployments": []})]
        )
        fake.routes[("GET", "/api/v4/items/deployments")] = lambda r: next(responses)
        _client(fake).find_deployment_id("x")
        assert fake.login_count == 2

    def test_login_rechazado_lanza_error_de_autenticacion(self) -> None:
        isard = IsardClient(
            _settings(), transport=httpx.MockTransport(lambda r: httpx.Response(401))
        )
        with pytest.raises(IsardAuthError):
            isard.find_deployment_id("x")

    def test_login_con_error_de_servidor_es_indisponibilidad(self) -> None:
        isard = IsardClient(
            _settings(), transport=httpx.MockTransport(lambda r: httpx.Response(503))
        )
        with pytest.raises(IsardUnavailable):
            isard.find_deployment_id("x")

    def test_sin_conexion_es_indisponibilidad(self) -> None:
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("sin red")

        isard = IsardClient(_settings(), transport=httpx.MockTransport(boom))
        with pytest.raises(IsardUnavailable):
            isard.find_deployment_id("x")

    def test_la_contrasena_no_se_filtra_en_el_repr(self) -> None:
        assert "s3cret" not in repr(_settings())


class TestErrors:
    @pytest.mark.parametrize(
        ("status", "expected"),
        [(404, IsardNotFound), (409, IsardConflict), (400, IsardRequestError)],
    )
    def test_los_4xx_se_tipifican(self, fake: FakeIsard, status: int, expected: type) -> None:
        fake.routes[("PUT", "/api/v4/item/deployment/d1/start")] = httpx.Response(
            status, json={"description_code": "boom", "description": "detalle"}
        )
        with pytest.raises(expected) as info:
            _client(fake).start_deployment("d1")
        assert info.value.code == "boom"
        assert info.value.status_code == status
        assert not info.value.retryable

    @pytest.mark.parametrize(
        ("status", "code"),
        [(429, "too_many_requests"), (428, "precondition_required"), (400, "desktops_quota_exceeded")],
    )
    def test_limites_y_cuotas_son_reintentables(self, fake: FakeIsard, status: int, code: str) -> None:
        fake.routes[("PUT", "/api/v4/item/deployment/d1/start")] = httpx.Response(
            status, json={"description_code": code}
        )
        with pytest.raises(IsardRequestError) as info:
            _client(fake).start_deployment("d1")
        assert info.value.retryable

    def test_los_5xx_son_reintentables(self, fake: FakeIsard) -> None:
        fake.routes[("PUT", "/api/v4/item/deployment/d1/start")] = httpx.Response(500)
        with pytest.raises(IsardUnavailable) as info:
            _client(fake).start_deployment("d1")
        assert info.value.retryable


class TestTemplates:
    def test_lista_las_plantillas_de_la_categoria_con_su_propietario(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/admin/items/templates")] = httpx.Response(
            200, json=[{"id": "t1", "name": "PLC Siemens", "icon": "", "user": "u-ana", "category": "c"}]
        )
        fake.routes[("GET", "/api/v4/item/template/t1/get-info")] = httpx.Response(
            200, json={"id": "t1", "name": "PLC Siemens", "description": "Laboratorio", "status": "Stopped"}
        )
        [tpl] = _client(fake).list_templates()
        assert (tpl.id, tpl.name, tpl.description, tpl.owner_id, tpl.status) == (
            "t1", "PLC Siemens", "Laboratorio", "u-ana", "Stopped",
        )

    def test_traspasa_las_plantillas_de_un_usuario(self, fake: FakeIsard) -> None:
        path = "/api/v4/admin/item/user/migrate/resource/template/u-1/u-2"
        fake.routes[("PUT", path)] = httpx.Response(204)
        _client(fake).migrate_templates("u-1", "u-2")
        assert len(fake.calls("PUT", path)) == 1


class TestDirectory:
    def test_grupos(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/admin/items/groups")] = httpx.Response(
            200,
            json=[{"id": "g1", "name": "IES X", "external_app_id": "remaket", "external_gid": "center:1"},
                  {"id": "g2", "name": "Main", "external_app_id": None, "external_gid": None}],
        )
        fake.routes[("POST", "/api/v4/admin/item/group")] = httpx.Response(200, json={"id": "g3"})
        fake.routes[("PUT", "/api/v4/admin/item/group/g1")] = httpx.Response(204)
        isard = _client(fake, category_id="cat-remaket")

        assert [(g.id, g.external_gid) for g in isard.list_groups()] == [("g1", "center:1"), ("g2", None)]
        assert isard.create_group("IES Y", "center:2") == "g3"
        body = json.loads(fake.calls("POST", "/api/v4/admin/item/group")[0].content)
        assert (body["parent_category"], body["external_app_id"], body["external_gid"]) == (
            "cat-remaket", "remaket", "center:2",
        )
        isard.rename_group("g1", "IES X renombrado")
        assert json.loads(fake.calls("PUT", "/api/v4/admin/item/group/g1")[0].content) == {
            "id": "g1", "name": "IES X renombrado",
        }

    def test_usuarios(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/admin/items/users")] = httpx.Response(
            200,
            json=[{"id": "u1", "username": "ana@x.eus", "name": "Ana", "email": "ana@x.eus",
                   "role": "advanced", "group": "g1", "active": True, "provider": "local"}],
        )
        fake.routes[("POST", "/api/v4/admin/item/user")] = httpx.Response(200, json={"id": "u2"})
        fake.routes[("PUT", "/api/v4/admin/item/user/u1")] = httpx.Response(204)
        isard = _client(fake, category_id="cat-remaket")

        [user] = isard.list_users()
        assert (user.username, user.role, user.group, user.active) == ("ana@x.eus", "advanced", "g1", True)
        assert isard.create_user(
            username="ben@x.eus", name="Ben", email="ben@x.eus", role="advanced", group_id="g1",
            password="Secreta-2026!",
        ) == "u2"
        body = json.loads(fake.calls("POST", "/api/v4/admin/item/user")[0].content)
        assert (body["provider"], body["category"], body["password"]) == ("local", "cat-remaket", "Secreta-2026!")
        isard.update_user("u1", password="Nueva-2026!", active=False)
        assert json.loads(fake.calls("PUT", "/api/v4/admin/item/user/u1")[0].content) == {
            "password": "Nueva-2026!", "active": False,
        }


class TestDeployments:
    def test_crea_un_deployment_de_una_maquina_para_la_cuenta_tecnica(
        self, fake: FakeIsard
    ) -> None:
        fake.routes[("POST", "/api/v4/item/deployment")] = httpx.Response(201, json={"id": "dep-1"})
        isard = _client(fake)
        assert isard.create_deployment("remaket-abc", "tpl-1", "Reserva abc") == "dep-1"

        body = json.loads(fake.calls("POST", "/api/v4/item/deployment")[0].content)
        assert body["name"] == "remaket-abc"
        assert body["allowed"] == {"users": ["svc-user"], "groups": False}  # por defecto, el worker
        assert body["create_owner_desktop"] is False
        assert body["visible"] is False
        assert body["desktops"][0]["template_id"] == "tpl-1"

    def test_la_maquina_puede_ser_de_otro_usuario(self, fake: FakeIsard) -> None:
        fake.routes[("POST", "/api/v4/item/deployment")] = httpx.Response(201, json={"id": "dep-2"})
        _client(fake).create_deployment("remaket-x", "tpl-1", owner_id="usr-maqueta")
        body = json.loads(fake.calls("POST", "/api/v4/item/deployment")[0].content)
        assert body["allowed"] == {"users": ["usr-maqueta"], "groups": False}

    def test_busca_deployments_por_nombre(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/items/deployments")] = httpx.Response(
            200, json={"deployments": [{"id": "d1", "name": "uno"}, {"id": "d2", "name": "dos"}]}
        )
        isard = _client(fake)
        assert isard.find_deployment_id("dos") == "d2"
        assert isard.find_deployment_id("tres") is None
        assert isard.deployment_exists("d1") is True
        assert isard.deployment_exists("zz") is False
        assert [(d.id, d.name) for d in isard.list_deployments()] == [("d1", "uno"), ("d2", "dos")]

    def test_estado_del_deployment(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/item/deployment/d1/videowall")] = httpx.Response(
            200, json={"visible": False, "desktops": [{"id": "x1", "status": "Started"}]}
        )
        state = _client(fake).get_deployment_state("d1")
        assert (state.desktop_id, state.status, state.visible) == ("x1", "Started", False)

    def test_estado_sin_escritorios_todavia(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/item/deployment/d1/videowall")] = httpx.Response(
            200, json={"visible": False, "desktops": []}
        )
        assert _client(fake).get_deployment_state("d1").status is None

    @pytest.mark.parametrize(
        ("visible", "stop", "body"),
        [
            (True, False, {"visible": True}),
            (False, False, {"visible": False}),
            (False, True, {"visible": False, "stop_started_domains": True}),
        ],
    )
    def test_la_visibilidad_se_fija_de_forma_idempotente(
        self, fake: FakeIsard, visible: bool, stop: bool, body: dict
    ) -> None:
        fake.routes[("PUT", "/api/v4/item/deployment/d1/visibility")] = httpx.Response(
            200, json={"id": "d1", "tag_visible": visible}
        )
        _client(fake).set_visible("d1", visible, stop=stop)
        [request] = fake.calls("PUT", "/api/v4/item/deployment/d1/visibility")
        assert json.loads(request.content) == body


class TestViewer:
    CSV = (
        "username,name,email,desktop_name,url\n"
        "svc,Servicio,,remaket-abc,https://localhost/vw/AbC_123-xyz\n"
    )

    def test_extrae_el_token_del_csv(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/item/deployment/d1/download-csv")] = httpx.Response(
            200, text=self.CSV
        )
        assert _client(fake).get_viewer_token("d1") == "AbC_123-xyz"

    def test_sin_enlace_lanza_not_found(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/item/deployment/d1/download-csv")] = httpx.Response(
            200, text="username,name,email,desktop_name,url\n"
        )
        with pytest.raises(IsardNotFound):
            _client(fake).get_viewer_token("d1")

    def test_la_url_usa_la_base_publica_configurada(self, fake: FakeIsard) -> None:
        assert _client(fake).viewer_url("tok") == "https://vdi.example.org/vw/tok"

    def test_sin_base_publica_usa_la_url_de_la_api(self, fake: FakeIsard) -> None:
        assert _client(fake, public_url="").viewer_url("tok") == "https://isard.test/vw/tok"


class TestRecycleBin:
    def test_purga_solo_las_entradas_del_deployment_indicado(self, fake: FakeIsard) -> None:
        fake.routes[("GET", "/api/v4/items/recycle-bin")] = httpx.Response(
            200,
            json={
                "entries": [
                    {"id": "r1", "item_type": "deployment", "item_name": "remaket-abc", "status": "recycled"},
                    {"id": "r2", "item_type": "deployment", "item_name": "otro", "status": "recycled"},
                    {"id": "r3", "item_type": "desktop", "item_name": "remaket-abc", "status": "recycled"},
                    {"id": "r4", "item_type": "deployment", "item_name": "remaket-abc", "status": "deleting"},
                ]
            },
        )
        fake.routes[("DELETE", "/api/v4/item/recycle-bin/r1")] = httpx.Response(202, json={})

        assert _client(fake).purge_recycle_bin("remaket-abc") == 1
        deleted = [r.url.path for r in fake.requests if r.method == "DELETE"]
        assert deleted == ["/api/v4/item/recycle-bin/r1"]
