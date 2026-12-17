"""De punta a punta con un MikroTik virtual (CHR): `make chr` y `make test-chr`.

A diferencia del resto de tests de integración, aquí no se hace de gateway por
HTTP: un RouterOS de verdad ejecuta la orden de alta, el agente y la
configuración que genera ReMaKET, con un segundo CHR como equipo de la maqueta
en su LAN (`scripts/chr-dev.sh`). Comprueba lo que los tests unitarios no
pueden: que RouterOS acepta los scripts tal como se generan.

Necesita el stack con `GATEWAY_API_URL=http://10.0.2.2:<WEB_BIND_PORT>/api`
(dentro de QEMU, 10.0.2.2 es el propio equipo),
`GATEWAY_MANAGEMENT_NETWORKS=10.0.2.2/32` (para que el test entre en el gateway
por su REST) y, para que vaya rápido, `GATEWAY_HEARTBEAT_SECONDS=10`. Los CHR
deben estar recién arrancados de fábrica (`make chr`). No se ejecuta con
`make test-integration`.
"""

import os

import httpx
import pytest

from conftest import Api, World, expect, unique
from test_gateways import _vpn_conf
from test_isard import eventually, mockup_body

pytestmark = pytest.mark.chr

GATEWAY_REST = f"http://127.0.0.1:{os.environ.get('CHR_REST_PORT', '8780')}/rest"
PLC_IP = "192.168.88.10"  # el equipo que arranca `chr-dev.sh plc`
HEARTBEAT_SECONDS = int(os.environ.get("GATEWAY_HEARTBEAT_SECONDS", "60"))


def _wait(check, what: str, beats: int = 6):
    """Espera unos cuantos heartbeats (más margen para el arranque de RouterOS)."""
    return eventually(check, what, timeout=HEARTBEAT_SECONDS * beats + 60)


class Router:
    """El REST de RouterOS del gateway virtual (por la red del centro, ether1)."""

    def __init__(self, password: str = "") -> None:
        self._client = httpx.Client(base_url=GATEWAY_REST, auth=("admin", password), timeout=30)

    def run(self, script: str) -> None:
        response = self._client.post("/execute", json={"script": script, "as-string": ""})
        # La orden de alta aplica ya la configuración, que cambia la contraseña de admin
        # y RouterOS cierra la sesión REST que la ejecutaba: el alta ha ido bien.
        closed = response.status_code == 400 and "Session closed" in response.text
        assert response.status_code == 200 or closed, response.text

    def get(self, path: str) -> list | dict:
        response = self._client.get(path)
        assert response.status_code == 200, f"{path}: {response.status_code} {response.text[:300]}"
        return response.json()


def test_a_real_routeros_gateway_end_to_end(world: World, admin: Api) -> None:
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    created = expect(admin.post("/gateways", json={"name": unique("chr"), "training_center_id": center}), 201)
    gateway_id = created["gateway"]["id"]

    def gateway() -> dict:
        return next(g for g in expect(admin.get("/gateways"), 200) if g["id"] == gateway_id)

    def applied() -> bool:
        g = gateway()
        return g["connection"] == "ONLINE" and g["config_state"] == "APPLIED"

    # 1. Alta: la orden tal como la muestra ReMaKET, pegada en el terminal de RouterOS.
    Router().run(created["command"])
    _wait(applied, "gateway en línea y con la configuración aplicada")
    g = gateway()
    assert g["agent_outdated"] is False and g["model"] and g["routeros_version"]

    # 2. La contraseña custodiada es la de admin, y la configuración endurece el gateway.
    password = expect(admin.post(f"/gateways/{gateway_id}/admin-password"), 200)["password"]
    router = Router(password)
    services = {s["name"]: s["disabled"] for s in router.get("/ip/service")}
    assert all(services[name] == "true" for name in ("telnet", "ftp", "api", "api-ssl"))
    wan_rules = [r for r in router.get("/ip/firewall/filter") if r.get("in-interface") == "ether1"]
    assert wan_rules[-1]["action"] == "drop"
    assert httpx.get(f"{GATEWAY_REST}/system/identity", auth=("admin", ""), timeout=10).status_code == 401

    # 3. El centro asigna el gateway a la maqueta y define su red: el gateway llega al PLC.
    expect(teacher.api.put(f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": mockup["id"]}), 200)
    network = {
        "subnet": "192.168.88.0/24", "router_ip": "192.168.88.1", "dhcp_enabled": True,
        "dhcp_start": "192.168.88.100", "dhcp_end": "192.168.88.150",
        "devices": [{"name": "PLC", "ip": PLC_IP}],
    }
    expect(
        teacher.api.patch(
            f"/mockups/manage/{mockup['id']}",
            json=mockup_body(mockup, gateway_id=gateway_id, network=network),
        ),
        200,
    )

    def plc_reachable() -> bool:
        detail = expect(teacher.api.get(f"/mockups/manage/{mockup['id']}"), 200)
        return [d["reachable"] for d in detail["network"]["devices"]] == [True]

    _wait(plc_reachable, "el gateway informa de que el PLC responde")
    assert [p["name"] for p in router.get("/ip/pool")].count("remaket-lan") == 1

    # 4. Con la Remote VPN subida, RouterOS acepta el túnel, el NAT 1:1 y el cortafuegos.
    version_before = gateway()["config_applied_at"]
    expect(admin.put(f"/gateways/{gateway_id}/isard/vpn", json={"conf": _vpn_conf()}), 200)
    _wait(lambda: applied() and gateway()["config_applied_at"] != version_before, "configuración con el túnel")
    assert [w["name"] for w in router.get("/interface/wireguard")] == ["remaket-isard"]
    published = gateway()["published_subnet"]
    netmap = [r for r in router.get("/ip/firewall/nat") if r.get("action") == "netmap"]
    assert [(r["dst-address"], r["to-addresses"]) for r in netmap] == [(published, "192.168.88.0/24")]
    # Sin IsardVDI de verdad, el túnel no sube: el agente comprueba el endpoint (vdi.example.org no existe).
    diagnosis = _wait(lambda: gateway()["tunnel_diagnosis"], "diagnóstico del túnel caído")
    assert (diagnosis["cause"], diagnosis["dns_ok"]) == ("DNS", False)

    # 5. Registro a petición, sin el secreto del gateway.
    expect(admin.post(f"/gateways/{gateway_id}/action", json={"action": "send-log"}), 200)
    log = _wait(
        lambda: (body := expect(admin.get(f"/gateways/{gateway_id}/log"), 200))["lines"] and body,
        "registro del gateway",
    )
    messages = [line["message"] for line in log["lines"]]
    assert any(m.startswith("remaket: configuracion") for m in messages)
    assert not any("remaket-secret" in m and "source=" in m for m in messages)

    # 6. Copias: un cambio hecho a mano en el gateway se detecta.
    _wait(lambda: expect(admin.get(f"/gateways/{gateway_id}/backups"), 200), "primera copia")
    router.run("/system identity set name=tocado-a-mano")
    expect(admin.post(f"/gateways/{gateway_id}/action", json={"action": "backup"}), 200)
    manual = _wait(
        lambda: next(
            (
                b for b in expect(admin.get(f"/gateways/{gateway_id}/backups"), 200)
                if b["manual_change"] and "/system identity" in b["changed_sections"]
            ),
            None,
        ),
        "copia con el cambio manual",
    )
    # Lo demás que cambió en el gateway lo aplicó ReMaKET: no es manual.
    others = [b for b in expect(admin.get(f"/gateways/{gateway_id}/backups"), 200) if b["manual_change"]]
    assert others == [manual]
    backup = admin.get(f"/gateways/{gateway_id}/backups/{manual['id']}")
    assert "set name=tocado-a-mano" in backup.text and "remaket-secret" not in backup.text

    # Rotar la contraseña: la anterior se conserva hasta que el gateway informa de la nueva.
    url = f"/gateways/{gateway_id}/admin-password"
    _wait(lambda: expect(admin.post(url), 200)["applied"], "contraseña confirmada")
    expect(admin.post(f"{url}/rotate"), 200)
    assert expect(admin.post(url), 200)["previous_password"] == password
    rotated = _wait(
        lambda: (body := expect(admin.post(url), 200))["applied"] and body, "contraseña nueva confirmada"
    )
    assert rotated["previous_password"] is None and rotated["password"] != password
    for value, status in ((password, 401), (rotated["password"], 200)):
        probe = httpx.get(f"{GATEWAY_REST}/system/identity", auth=("admin", value), timeout=10)
        assert probe.status_code == status

    # 7. Reinicio remoto: vuelve en línea con el contador de encendido a cero.
    uptime = gateway()["uptime_seconds"]
    expect(admin.post(f"/gateways/{gateway_id}/action", json={"action": "reboot"}), 200)
    _wait(
        lambda: (g := gateway())["uptime_seconds"] is not None and g["uptime_seconds"] < uptime and applied(),
        "gateway reiniciado y de vuelta",
        beats=12,
    )

    expect(admin.delete(f"/gateways/{gateway_id}"), 204)
