"""Conexión de los gateways con IsardVDI: subred publicada, .conf de la Remote VPN y cifrado."""

import base64

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import ConflictError, ServiceUnavailableError, ValidationError
from app.models import Gateway
from app.models.enums import Role
from app.services import gateway_vpn


def _key(byte: int) -> str:
    # Claves fijas: forman parte de los IDs de los tests parametrizados, que
    # deben ser iguales en cada ejecución (p. ej. para repartirlos con pytest-xdist).
    return base64.b64encode(bytes([byte]) * 32).decode()


PRIVATE, SERVER = _key(1), _key(2)


def conf(address: str = "10.0.0.9", **over: str) -> str:
    values = {
        "Address": address, "PrivateKey": PRIVATE, "MTU": "1440", "PublicKey": SERVER,
        "Endpoint": "vdi.example.org:443", "AllowedIPs": "10.2.0.0/16", "PersistentKeepalive": "25",
        **over,
    }
    return (
        "[Interface]\n"
        f"Address = {values['Address']}\nPrivateKey = {values['PrivateKey']}\nMTU = {values['MTU']}\n\n"
        "[Peer]\n"
        f"PublicKey = {values['PublicKey']}\nEndpoint = {values['Endpoint']}\n"
        f"AllowedIPs = {values['AllowedIPs']}\nPersistentKeepalive = {values['PersistentKeepalive']}\n"
    )


@pytest.fixture(autouse=True)
def secrets_key(monkeypatch: pytest.MonkeyPatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "gateway_secrets_key", key)
    return key


# ── .conf ─────────────────────────────────────────────────────────────────────


def test_parses_the_conf_isard_generates() -> None:
    parsed = gateway_vpn.parse_conf(conf())
    assert parsed.address == "10.0.0.9"
    assert parsed.private_key == PRIVATE
    assert parsed.peer_public_key == SERVER
    assert parsed.endpoint == "vdi.example.org:443"
    assert parsed.allowed_ips == ("10.2.0.0/16",)
    assert (parsed.mtu, parsed.keepalive) == (1440, 25)
    # Con /32 explícito también vale.
    assert gateway_vpn.parse_conf(conf("10.0.0.9/32")).address == "10.0.0.9"


@pytest.mark.parametrize(
    "text",
    [
        "esto no es un conf",
        "[Interface]\nAddress = 10.0.0.9\n",
        conf("10.0.0.0/24"),
        conf("no-es-ip"),
        conf(PrivateKey="corta"),
        conf(PublicKey="!!!"),
        conf(Endpoint="vdi.example.org"),
        conf(Endpoint="vdi.example.org:99999"),
        conf(AllowedIPs="no-es-red"),
        conf(MTU="mucho"),
        conf() + "#" * 5000,
    ],
)
def test_rejects_invalid_confs(text: str) -> None:
    with pytest.raises(ValidationError):
        gateway_vpn.parse_conf(text)


# ── Cifrado ───────────────────────────────────────────────────────────────────


def test_encrypts_with_the_configured_key() -> None:
    token = gateway_vpn.encrypt(conf())
    assert PRIVATE not in token
    assert gateway_vpn.decrypt(token) == conf()


def test_without_key_secrets_cannot_be_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gateway_secrets_key", "")
    with pytest.raises(ServiceUnavailableError):
        gateway_vpn.encrypt("x")
    monkeypatch.setattr(settings, "gateway_secrets_key", "no-es-fernet")
    with pytest.raises(ServiceUnavailableError):
        gateway_vpn.encrypt("x")


def test_a_different_key_cannot_decrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    token = gateway_vpn.encrypt("secreto")
    monkeypatch.setattr(settings, "gateway_secrets_key", Fernet.generate_key().decode())
    with pytest.raises(ServiceUnavailableError):
        gateway_vpn.decrypt(token)


# ── Subred publicada ──────────────────────────────────────────────────────────


def test_published_subnets_are_unique_and_sequential(db_session: Session) -> None:
    subnets = []
    for i in range(3):
        gateway = Gateway(name=f"g{i}")
        subnets.append(gateway_vpn.ensure_published_subnet(db_session, gateway))
        db_session.add(gateway)
        db_session.commit()
    assert subnets == ["10.3.0.0/24", "10.3.1.0/24", "10.3.2.0/24"]
    # Un hueco (gateway borrado) se reutiliza.
    db_session.delete(db_session.query(Gateway).filter_by(name="g1").one())
    db_session.commit()
    assert gateway_vpn.ensure_published_subnet(db_session, Gateway(name="g3")) == "10.3.1.0/24"


def test_the_pool_can_run_out(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "gateway_published_pool", "10.3.0.0/23")
    for i in range(2):
        gateway = Gateway(name=f"g{i}")
        gateway_vpn.ensure_published_subnet(db_session, gateway)
        db_session.add(gateway)
        db_session.commit()
    with pytest.raises(ConflictError):
        gateway_vpn.ensure_published_subnet(db_session, Gateway(name="otro"))


# ── API ───────────────────────────────────────────────────────────────────────


@pytest.fixture()
def admin(make_user, auth_headers) -> dict:
    return auth_headers(make_user(email="admin@x.local", role=Role.ADMIN))


def _gateway(client: TestClient, admin: dict, name: str = "hex-01") -> dict:
    response = client.post("/gateways", json={"name": name}, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()["gateway"]


def test_new_gateways_get_a_published_subnet(client: TestClient, admin: dict) -> None:
    first, second = _gateway(client, admin, "hex-01"), _gateway(client, admin, "hex-02")
    assert (first["published_subnet"], second["published_subnet"]) == ("10.3.0.0/24", "10.3.1.0/24")
    assert first["vpn_configured"] is False


def test_isard_setup_tells_the_isard_admin_what_to_create(client: TestClient, admin: dict) -> None:
    gateway = _gateway(client, admin)
    setup = client.get(f"/gateways/{gateway['id']}/isard", headers=admin).json()
    assert setup == {
        "gateway_id": gateway["id"],
        "gateway_name": "hex-01",
        "vpn_name": "remaket-hex-01",
        "published_subnet": "10.3.0.0/24",
        "isard_group_name": "Gateway hex-01",
        "isard_group_ready": False,
        "isard_synced": False,
        "vpn_configured": False,
        "vpn_address": None,
        "vpn_endpoint": None,
        "vpn_configured_at": None,
    }


def test_old_gateways_get_their_subnet_when_opening_the_setup(
    client: TestClient, admin: dict, db_session: Session
) -> None:
    gateway = _gateway(client, admin)
    db_session.get(Gateway, gateway["id"]).published_subnet = None
    db_session.commit()
    setup = client.get(f"/gateways/{gateway['id']}/isard", headers=admin).json()
    assert setup["published_subnet"] == "10.3.0.0/24"


def test_uploading_the_conf_stores_it_encrypted(
    client: TestClient, admin: dict, db_session: Session
) -> None:
    gateway = _gateway(client, admin)
    response = client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    assert response.status_code == 200, response.text
    setup = response.json()
    assert (setup["vpn_configured"], setup["vpn_address"], setup["vpn_endpoint"]) == (
        True, "10.0.0.9", "vdi.example.org:443",
    )
    assert PRIVATE not in response.text

    row = db_session.get(Gateway, gateway["id"])
    db_session.refresh(row)
    assert PRIVATE not in row.vpn_conf_encrypted
    assert PRIVATE in gateway_vpn.decrypt(row.vpn_conf_encrypted)
    [listed] = client.get("/gateways", headers=admin).json()
    assert listed["vpn_configured"] is True
    assert PRIVATE not in client.get("/gateways", headers=admin).text


def test_the_same_vpn_cannot_serve_two_gateways(client: TestClient, admin: dict) -> None:
    first, second = _gateway(client, admin, "hex-01"), _gateway(client, admin, "hex-02")
    assert client.put(f"/gateways/{first['id']}/isard/vpn", json={"conf": conf()}, headers=admin).status_code == 200
    clash = client.put(f"/gateways/{second['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    assert clash.status_code == 409
    assert "hex-01" in clash.json()["detail"]
    # Volver a subir el del mismo gateway (sustituirlo) sí vale.
    again = client.put(f"/gateways/{first['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    assert again.status_code == 200


def test_invalid_conf_and_missing_key(client: TestClient, admin: dict, monkeypatch) -> None:
    gateway = _gateway(client, admin)
    bad = client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": "hola"}, headers=admin)
    assert bad.status_code == 400
    monkeypatch.setattr(settings, "gateway_secrets_key", "")
    unconfigured = client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    assert unconfigured.status_code == 503


def test_removing_the_conf(client: TestClient, admin: dict) -> None:
    gateway = _gateway(client, admin)
    client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=admin)
    removed = client.delete(f"/gateways/{gateway['id']}/isard/vpn", headers=admin).json()
    assert (removed["vpn_configured"], removed["vpn_address"]) == (False, None)


def test_only_admins_see_the_isard_setup(client: TestClient, admin: dict, make_center, make_user, auth_headers) -> None:
    gateway = _gateway(client, admin)
    center = make_center()
    teacher = auth_headers(make_user(email="t@x.local", role=Role.TEACHER, training_center_id=center.id))
    assert client.get(f"/gateways/{gateway['id']}/isard", headers=teacher).status_code == 403
    assert client.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": conf()}, headers=teacher).status_code == 403
