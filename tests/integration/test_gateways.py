"""Gateways de las maquetas: alta con código de un solo uso y heartbeats.

El test hace de gateway: descarga el script de alta como lo haría RouterOS con
``/tool fetch``, saca de él el secreto del agente y envía heartbeats.
"""

import base64
import os

from conftest import Api, World, expect, extract, unique
from test_isard import create_template, eventually, isard_user, linked_teacher, mockup_body, template_ids

HEARTBEAT = {
    "serial": "HGX0000TEST",
    "model": "E60iUGS",
    "version": "7.25.2",
    "uptime": 120,
    "cpu-load": 1,
    "free-memory": 150_000_000,
    "wan-address": "172.16.4.37/24",
    "wireguard": [{"interface": "wg-isard", "last-handshake": 20}],
    "agent-version": 1,
}


def _enroll(anonymous: Api, command: str) -> str:
    token = extract(r'/gateways/enroll/([A-Za-z0-9_-]+)"', command)
    response = anonymous.get(f"/gateways/enroll/{token}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")
    assert "/system scheduler add name=remaket-heartbeat" in response.text
    # El código solo vale una vez.
    assert anonymous.get(f"/gateways/enroll/{token}").status_code == 404
    return extract(r'name=remaket-secret [^\n]*source="([A-Za-z0-9_-]+)"', response.text)


def test_gateway_enrolls_reports_and_the_center_assigns_it(
    world: World, admin: Api, anonymous: Api
) -> None:
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    name = unique("hex")

    created = expect(admin.post("/gateways", json={"name": name, "training_center_id": center}), 201)
    assert created["gateway"]["connection"] == "PENDING"
    secret = _enroll(anonymous, created["command"])

    gateway = Api(secret)
    beat = expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)
    assert beat["interval"] == 60 and beat["config"]

    # El gateway descarga su configuración, la aplica y lo confirma.
    script = gateway.get("/gateways/config")
    assert script.status_code == 200 and script.headers["content-type"].startswith("text/plain")
    assert 'address=192.168.88.1/24 interface="bridge"' in script.text
    assert gateway.post("/gateways/config/applied", json={"config": beat["config"]}).status_code == 204

    listed = [g for g in expect(admin.get("/gateways"), 200) if g["name"] == name]
    assert [(g["connection"], g["tunnel"], g["serial"], g["config_state"]) for g in listed] == [
        ("ONLINE", "UP", "HGX0000TEST", "APPLIED")
    ]

    # El profesorado del centro lo ve y lo asigna a su maqueta.
    gateway_id = created["gateway"]["id"]
    [listed_for_center] = expect(teacher.api.get("/gateways/center"), 200)
    assert (listed_for_center["id"], listed_for_center["mockup_id"]) == (gateway_id, None)
    assigned = expect(
        teacher.api.put(f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": mockup["id"]}), 200
    )
    assert assigned["mockup_id"] == mockup["id"]

    detail = expect(teacher.api.get(f"/mockups/manage/{mockup['id']}"), 200)
    assert detail["gateway"]["connection"] == "ONLINE"
    assert "serial" not in detail["gateway"]

    # Al borrarlo, el gateway deja de ser reconocido.
    expect(admin.delete(f"/gateways/{created['gateway']['id']}"), 204)
    assert gateway.post("/gateways/heartbeat", json=HEARTBEAT).status_code == 401


def test_gateway_endpoints_are_closed_to_strangers(world: World, anonymous: Api) -> None:
    teacher = world.teacher(world.center())
    assert teacher.api.get("/gateways").status_code == 403
    assert expect(teacher.api.get("/gateways/center"), 200) == []
    assert anonymous.get("/gateways/center").status_code == 401
    assert anonymous.get("/gateways").status_code == 401
    assert anonymous.post("/gateways/heartbeat", json=HEARTBEAT).status_code == 401
    assert Api("inventado").post("/gateways/heartbeat", json=HEARTBEAT).status_code == 401
    assert anonymous.get("/gateways/enroll/inventado").status_code == 404
    assert anonymous.get("/gateways/config").status_code == 401
    assert Api("inventado").post("/gateways/config/applied", json={"config": "x"}).status_code == 401


def test_other_centers_cannot_take_a_gateway(world: World, admin: Api) -> None:
    center, other = world.center(), world.center()
    created = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)
    outsider = world.teacher(other)
    foreign_mockup = world.mockup(outsider)

    assert expect(outsider.api.get("/gateways/center"), 200) == []
    response = outsider.api.put(
        f"/gateways/center/{created['gateway']['id']}/mockup", json={"mockup_id": foreign_mockup["id"]}
    )
    assert response.status_code == 404


def _vpn_conf() -> str:
    key = lambda: base64.b64encode(os.urandom(32)).decode()  # noqa: E731
    address = f"10.0.{os.urandom(1)[0]}.{os.urandom(1)[0] or 1}"
    return (
        f"[Interface]\nAddress = {address}\nPrivateKey = {key()}\nMTU = 1440\n\n"
        f"[Peer]\nPublicKey = {key()}\nEndpoint = vdi.example.org:443\nAllowedIPs = 10.2.0.0/16\n"
    )


def test_isard_access_follows_the_gateway_assignment(world: World, admin: Api) -> None:
    """El worker mete al usuario de IsardVDI de la maqueta en el grupo del gateway."""
    center = world.center()
    teacher = linked_teacher(world, center)
    template_id = create_template(teacher, unique("Plantilla"))
    eventually(lambda: template_id in template_ids(teacher), "catálogo sincronizado")
    mockup = world.mockup(teacher)
    expect(
        teacher.api.patch(f"/mockups/manage/{mockup['id']}", json=mockup_body(mockup, isard_template_id=template_id)),
        200,
    )
    gateway = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)["gateway"]
    assert gateway["published_subnet"].startswith("10.3.")
    gid = f"gateway:{gateway['id']}"

    def member() -> bool:
        user = isard_user(mockup["slug"]) or {}
        return gid in user.get("secondary_external_gids", [])

    expect(teacher.api.put(f"/gateways/center/{gateway['id']}/mockup", json={"mockup_id": mockup["id"]}), 200)
    eventually(member, "usuario de la maqueta en el grupo del gateway")
    setup = eventually(
        lambda: (s := expect(admin.get(f"/gateways/{gateway['id']}/isard"), 200))["isard_synced"] and s,
        "permisos al día",
    )
    assert (setup["vpn_name"], setup["published_subnet"]) == (f"remaket-{gateway['name']}", gateway["published_subnet"])
    assert setup["isard_group_ready"] is True

    # El admin de IsardVDI sube el .conf de la Remote VPN.
    uploaded = expect(admin.put(f"/gateways/{gateway['id']}/isard/vpn", json={"conf": _vpn_conf()}), 200)
    assert uploaded["vpn_configured"] is True
    assert "PrivateKey" not in str(expect(admin.get("/gateways"), 200))

    # Al liberar el gateway, la maqueta pierde el acceso.
    expect(teacher.api.put(f"/gateways/center/{gateway['id']}/mockup", json={"mockup_id": None}), 200)
    eventually(lambda: not member(), "usuario fuera del grupo del gateway")


def test_teachers_define_the_mockup_network_and_students_see_the_devices(
    world: World, admin: Api
) -> None:
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    gateway = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)["gateway"]
    network = {
        "subnet": "192.168.0.0/24", "router_ip": "192.168.0.254", "dhcp_enabled": False,
        "dhcp_start": "192.168.0.100", "dhcp_end": "192.168.0.150",
        "devices": [{"name": "PLC", "ip": "192.168.0.10"}],
    }
    saved = expect(
        teacher.api.patch(
            f"/mockups/manage/{mockup['id']}",
            json=mockup_body(mockup, gateway_id=gateway["id"], network=network),
        ),
        200,
    )
    published = gateway["published_subnet"].rsplit(".", 1)[0]
    assert saved["network"]["devices"] == [
        {"name": "PLC", "ip": "192.168.0.10", "published_ip": f"{published}.10", "reachable": None}
    ]
    # Una red no válida se rechaza.
    bad = teacher.api.patch(
        f"/mockups/manage/{mockup['id']}",
        json=mockup_body(mockup, gateway_id=gateway["id"], network={**network, "subnet": "8.8.8.0/24"}),
    )
    assert bad.status_code == 400

    slot = world.slot(teacher, mockup["id"])
    student = world.student(world.center())
    world.reserve(student, slot["id"])
    [reservation] = [r for r in expect(student.api.get("/reservations/me"), 200) if r["mockup"]["id"] == mockup["id"]]
    assert reservation["mockup"]["devices"] == [
        {"name": "PLC", "address": f"{published}.10", "reachable": None}
    ]


def test_the_gateway_reports_which_devices_respond(world: World, admin: Api, anonymous: Api) -> None:
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    created = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)
    gateway = Api(_enroll(anonymous, created["command"]))
    network = {
        "subnet": "192.168.0.0/24", "router_ip": "192.168.0.254", "dhcp_enabled": False,
        "dhcp_start": "192.168.0.100", "dhcp_end": "192.168.0.150",
        "devices": [{"name": "PLC", "ip": "192.168.0.10"}, {"name": "HMI", "ip": "192.168.0.11"}],
    }
    expect(
        teacher.api.patch(
            f"/mockups/manage/{mockup['id']}",
            json=mockup_body(mockup, gateway_id=created["gateway"]["id"], network=network),
        ),
        200,
    )
    # El heartbeat le dice a qué equipos hacer ping; el siguiente trae el resultado.
    assert expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)["devices"] == [
        "192.168.0.10", "192.168.0.11",
    ]
    checks = [{"ip": "192.168.0.10", "up": True}, {"ip": "192.168.0.11", "up": False}]
    expect(gateway.post("/gateways/heartbeat", json={**HEARTBEAT, "devices": checks}), 200)

    detail = expect(teacher.api.get(f"/mockups/manage/{mockup['id']}"), 200)
    assert [(d["name"], d["reachable"]) for d in detail["network"]["devices"]] == [
        ("PLC", True), ("HMI", False),
    ]
    assert (detail["gateway"]["devices_up"], detail["gateway"]["devices_total"]) == (1, 2)
