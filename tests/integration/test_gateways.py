"""Gateways de las maquetas: alta con código de un solo uso y heartbeats.

El test hace de gateway: descarga el script de alta como lo haría RouterOS con
``/tool fetch``, saca de él el secreto del agente y envía heartbeats.
"""

import base64
import os
from concurrent.futures import ThreadPoolExecutor

from conftest import ADMIN_EMAIL, Api, Mailbox, World, expect, extract, unique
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
    assert Api("inventado").post("/gateways/log", json={"lines": []}).status_code == 401
    assert Api("inventado").post("/gateways/backup", json={"export": "x"}).status_code == 401


def test_nginx_limits_each_gateway(anonymous: Api) -> None:
    """Un gateway (o quien pruebe un secreto) que insiste demasiado recibe 429."""
    impostor = Api(unique("secreto-inventado"))
    codes = [impostor.post("/gateways/heartbeat", json=HEARTBEAT).status_code for _ in range(40)]
    assert codes[0] == 401 and codes[-1] == 429
    # El límite es por gateway: otro no se ve afectado.
    assert Api(unique("otro")).post("/gateways/heartbeat", json=HEARTBEAT).status_code == 401


def test_nginx_and_the_api_agree_on_the_authorization_header(admin: Api, anonymous: Api) -> None:
    """Las variantes de la cabecera no dan otro contador del límite: la API no las acepta."""
    created = expect(admin.post("/gateways", json={"name": unique("hex")}), 201)
    secret = _enroll(anonymous, created["command"])
    for value, status in ((f"Bearer {secret}", 200), (f"bearer {secret}", 401), (f"Bearer  {secret}", 401),
                          (f"Bearer\t{secret}", 401)):
        response = anonymous.post("/gateways/heartbeat", json=HEARTBEAT, headers={"Authorization": value})
        assert response.status_code == status, value


def test_simultaneous_heartbeats_deliver_an_action_once(admin: Api, anonymous: Api) -> None:
    for _ in range(4):
        created = expect(admin.post("/gateways", json={"name": unique("hex")}), 201)
        secret = _enroll(anonymous, created["command"])
        agents = [Api(secret) for _ in range(12)]
        expect(agents[0].post("/gateways/heartbeat", json=HEARTBEAT), 200)
        expect(admin.post(f"/gateways/{created['gateway']['id']}/action", json={"action": "reboot"}), 200)
        with ThreadPoolExecutor(len(agents)) as pool:
            responses = list(pool.map(lambda a: a.post("/gateways/heartbeat", json=HEARTBEAT), agents))
        assert [expect(r, 200)["action"] for r in responses].count("reboot") == 1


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
    body = {"name": unique("hex"), "training_center_id": center}
    gateway = expect(admin.post("/gateways", json=body), 201)["gateway"]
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
    body = {"name": unique("hex"), "training_center_id": center}
    gateway = expect(admin.post("/gateways", json=body), 201)["gateway"]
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


def test_admins_send_remote_actions_through_the_heartbeat(world: World, admin: Api, anonymous: Api) -> None:
    teacher = world.teacher(world.center())
    created = expect(admin.post("/gateways", json={"name": unique("hex")}), 201)
    gateway_id = created["gateway"]["id"]
    secret = _enroll(anonymous, created["command"])
    gateway = Api(secret)
    expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)

    # Solo la administración; la acción espera al siguiente heartbeat y llega una vez.
    assert teacher.api.post(f"/gateways/{gateway_id}/action", json={"action": "reboot"}).status_code == 403
    pending = expect(admin.post(f"/gateways/{gateway_id}/action", json={"action": "send-log"}), 200)
    assert pending["pending_action"] == "send-log"
    assert expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)["action"] == "send-log"
    assert expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)["action"] is None

    lines = [
        {"time": "2030-01-01 10:00:00", "topics": ["script", "info"], "message": "remaket: configuracion aplicada"},
        {"time": "2030-01-01 10:00:01", "topics": ["system", "info"], "message": f"script added source={secret}"},
    ]
    assert gateway.post("/gateways/log", json={"lines": lines}).status_code == 204
    log = expect(admin.get(f"/gateways/{gateway_id}/log"), 200)
    assert log["lines"][0]["message"] == "remaket: configuracion aplicada"
    assert secret not in log["lines"][1]["message"]
    assert teacher.api.get(f"/gateways/{gateway_id}/log").status_code == 403

    # Reintentar solo si la configuración ha fallado.
    response = admin.post(f"/gateways/{gateway_id}/action", json={"action": "retry-config"})
    assert response.status_code == 409


def test_tunnel_alerts_reach_the_center_teachers(
    world: World, admin: Api, anonymous: Api, mailbox: Mailbox
) -> None:
    """El gateway-monitor-worker avisa al profesorado del túnel caído, y de su vuelta."""
    center = world.center()
    teacher = world.teacher(center)
    mockup = world.mockup(teacher)
    created = expect(admin.post("/gateways", json={"name": unique("hex"), "training_center_id": center}), 201)
    gateway_id = created["gateway"]["id"]
    gateway = Api(_enroll(anonymous, created["command"]))
    expect(teacher.api.put(f"/gateways/center/{gateway_id}/mockup", json={"mockup_id": mockup["id"]}), 200)
    expect(admin.put(f"/gateways/{gateway_id}/isard/vpn", json={"conf": _vpn_conf()}), 200)

    def alert(text: str):
        return eventually(
            lambda: next((m for m in mailbox.messages_to(teacher.email) if text in m.subject), None),
            f"aviso «{text}» al profesorado",
            timeout=60,
        )

    # El agente no resuelve el endpoint: la administración ve la causa probable; el profesorado, no.
    peer = {"interface": "remaket-isard", "last-handshake": 900, "endpoint": "vdi.example.org", "resolved": ""}
    stale = {**HEARTBEAT, "wireguard": [peer]}
    expect(gateway.post("/gateways/heartbeat", json=stale), 200)
    down = alert("no está conectada con IsardVDI")
    assert "/teacher/gateways" in down.html
    listed = next(g for g in expect(admin.get("/gateways"), 200) if g["id"] == gateway_id)
    assert listed["tunnel_diagnosis"]["cause"] == "DNS"
    assert listed["tunnel_diagnosis"]["endpoint"] == "vdi.example.org:443"
    center_view = next(g for g in expect(teacher.api.get("/gateways/center"), 200) if g["id"] == gateway_id)
    assert "tunnel_diagnosis" not in center_view

    fresh = {**HEARTBEAT, "wireguard": [{"interface": "remaket-isard", "last-handshake": 15}]}
    expect(gateway.post("/gateways/heartbeat", json=fresh), 200)
    alert("vuelve a estar conectada con IsardVDI")


EXPORT = """# 2030-01-01 10:00:00 by RouterOS 7.25.2
/ip address
add address=192.168.0.254/24 comment=remaket interface=bridge network=192.168.0.0
/system script
add name=remaket-secret owner=admin policy=read source={secret}
"""


def test_backups_spot_manual_changes_and_warn_the_admins(
    world: World, admin: Api, anonymous: Api, mailbox: Mailbox
) -> None:
    """ReMaKET pide el /export, guarda copias sin el secreto y avisa si alguien lo cambia a mano."""
    center = world.center()
    teacher = world.teacher(center)
    name = unique("hex")
    created = expect(admin.post("/gateways", json={"name": name, "training_center_id": center}), 201)
    gateway_id = created["gateway"]["id"]
    secret = _enroll(anonymous, created["command"])
    gateway = Api(secret)

    assert expect(gateway.post("/gateways/heartbeat", json=HEARTBEAT), 200)["action"] == "backup"
    text = EXPORT.format(secret=secret)
    assert gateway.post("/gateways/backup", json={"export": text}).status_code == 204
    changed = text.replace("192.168.0.254/24", "192.168.0.1/24")
    assert gateway.post("/gateways/backup", json={"export": changed}).status_code == 204

    newest, first = expect(admin.get(f"/gateways/{gateway_id}/backups"), 200)
    assert (newest["manual_change"], newest["changed_sections"], first["manual_change"]) == (
        True, ["/ip address"], False,
    )
    content = admin.get(f"/gateways/{gateway_id}/backups/{first['id']}")
    assert content.status_code == 200 and secret not in content.text and "remaket-secret" not in content.text
    assert teacher.api.get(f"/gateways/{gateway_id}/backups").status_code == 403

    eventually(
        lambda: next((m for m in mailbox.messages_to(ADMIN_EMAIL) if name in m.subject), None),
        "aviso de cambio manual a la administración",
        timeout=60,
    )
    assert not [m for m in mailbox.messages_to(teacher.email) if name in m.subject]

    expect(admin.post(f"/gateways/{gateway_id}/backups/{newest['id']}/reviewed"), 200)
    [listed] = [g for g in expect(admin.get("/gateways"), 200) if g["id"] == gateway_id]
    assert listed["manual_change_at"] is None
