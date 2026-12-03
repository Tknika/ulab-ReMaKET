"""Scripts de RouterOS que genera ReMaKET para los gateways."""

import re
from dataclasses import replace

import pytest

from app.integrations import routeros
from app.integrations.routeros.config import GatewayConfig, Tunnel, render_config, version

PLACEHOLDER = re.compile(r"\{\{[A-Z_]+\}\}")
SECRET = "s3cr3t-Token_" + "x" * 30
KEY_A = "A" * 43 + "="
KEY_B = "B" * 43 + "="


# ── Agente y alta ─────────────────────────────────────────────────────────────


def test_agent_carries_the_url_and_version_but_not_the_secret() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api/")

    assert ':local api "https://remaket.example/api"' in agent
    assert f'"agent-version"={routeros.AGENT_VERSION}' in agent
    # El secreto se lee de remaket-secret: la configuración puede reinstalar el agente.
    assert "remaket-secret" in agent
    assert not PLACEHOLDER.search(agent)


@pytest.mark.parametrize(
    "url",
    ['https://x/api" ; /system reset-configuration', "https://x/$secret", "ftp://x", "https://x/a b"],
)
def test_agent_rejects_urls_that_could_break_the_script(url: str) -> None:
    with pytest.raises(ValueError):
        routeros.render_agent(api_url=url)


@pytest.mark.parametrize("token", ["corto", 'x" ; :put 1' + "x" * 32, "a,b" + "x" * 32])
def test_enrollment_rejects_unsafe_secrets(token: str) -> None:
    with pytest.raises(ValueError):
        routeros.render_enrollment(api_url="https://x/api", secret=token, interval_seconds=60)


def test_agent_keeps_its_files_in_flash_and_can_undo_a_first_config() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api")
    # En los equipos con flash/ (hEX), lo que queda fuera está en RAM y se pierde al reiniciar.
    assert ':if ([:len [/file find where name="flash"]] > 0) do={ :set dir "flash/" }' in agent
    assert ':local good ($dir . "remaket-good.rsc")' in agent
    assert "dst-path=$incoming" in agent and "/import $incoming" in agent
    # Sin una configuración buena a la que volver, se deshace lo de ReMaKET y se reactiva lo demás.
    rollback = agent.split(":local rollback do={", 1)[1].split("\n}\n", 1)[0]
    assert '/ip dhcp-server network remove [find where comment="remaket"]' in rollback
    assert "/ip address set [find where disabled and !dynamic] disabled=no" in rollback
    assert "/ip dhcp-server set [find where disabled] disabled=no" in rollback
    assert agent.count("$rollback good=$good") == 2  # aplicación fallida e interrumpida


def test_enrollment_stores_the_secret_apart_and_installs_the_agent() -> None:
    script = routeros.render_enrollment(
        api_url="https://remaket.example/api",
        secret=SECRET,
        interval_seconds=60,
    )

    assert f'name=remaket-secret policy=read comment="ReMaKET: no editar" source="{SECRET}"' in script
    add = next(
        line for line in script.splitlines() if line.startswith("/system script add name=remaket-heartbeat")
    )
    body = add.split('source="', 1)[1][:-1]
    # Todo el agente va en una sola línea, con comillas y variables escapadas.
    assert "\\n" in body and "\n" not in body
    assert '\\"https://remaket.example/api\\"' in body
    assert "\\$api" in body
    assert SECRET not in body
    unescaped = [i for i, c in enumerate(body) if c == '"' and body[i - 1] != "\\"]
    assert unescaped == []
    assert "interval=60s" in script
    assert not PLACEHOLDER.search(script)


def test_enrollment_runs_the_first_heartbeat_in_the_background() -> None:
    # Si corriera en la sesión del terminal, el cambio de contraseña de admin que trae la
    # configuración cerraría la sesión y mataría el agente a mitad de la aplicación.
    script = routeros.render_enrollment(api_url="https://x/api", secret=SECRET, interval_seconds=60)
    assert ':execute script="/system script run remaket-heartbeat"' in script
    assert "\n/system script run remaket-heartbeat" not in script


def test_the_agent_never_runs_twice_at_once() -> None:
    agent = routeros.render_agent(api_url="https://x/api")
    guard = ':if ([:len [/system script job find where script="remaket-heartbeat"]] > 1) do={ :return "" }'
    first_command = next(line for line in agent.splitlines() if line and not line.startswith("#"))
    assert first_command == guard


def test_quote_escapes_routeros_specials() -> None:
    assert routeros.quote('a"b$c?d\\e\nf') == 'a\\"b\\$c\\?d\\\\e\\nf'


# ── Configuración ─────────────────────────────────────────────────────────────

TUNNEL = Tunnel(
    address="10.0.0.9", private_key=KEY_A, peer_public_key=KEY_B,
    endpoint_host="vdi.example.org", endpoint_port=443,
    allowed_ips=("10.2.0.0/16",), mtu=1440, keepalive=25,
)
BASE = GatewayConfig(
    agent_source=routeros.agent_source(api_url="https://remaket.example/api"),
    lan_interface="bridge", router_ip="192.168.88.1", local_subnet="192.168.88.0/24",
    published_subnet="10.3.5.0/24", tunnel=TUNNEL,
)


def test_config_with_tunnel_has_wireguard_nat_and_firewall() -> None:
    script = render_config(BASE)
    lines = script.splitlines()

    assert (
        f'/interface wireguard add name="remaket-isard" private-key="{KEY_A}" mtu=1440 comment="remaket"'
        in lines
    )
    assert any(
        f'public-key="{KEY_B}" endpoint-address="vdi.example.org" endpoint-port=443 '
        "allowed-address=10.2.0.0/16 persistent-keepalive=25s" in line
        for line in lines
    )
    assert '/ip address add address=10.0.0.9/32 interface="remaket-isard" comment="remaket"' in lines
    assert '/ip route add dst-address=10.2.0.0/16 gateway="remaket-isard" comment="remaket"' in lines
    assert "dst-address=10.3.5.0/24 action=netmap to-addresses=192.168.88.0/24" in script
    assert 'src-address=10.2.0.0/16 out-interface="bridge" action=masquerade' in script
    # Gestión cerrada desde IsardVDI, salvo ICMP.
    assert 'chain=input in-interface="remaket-isard" protocol=icmp action=accept' in script
    assert 'chain=input in-interface="remaket-isard" action=drop' in script
    # Solo lo traducido por el NAT 1:1 llega a la maqueta; nada más sale del túnel.
    assert "connection-nat-state=dstnat action=accept" in script
    assert 'chain=forward in-interface="remaket-isard" action=drop' in script


def _final_filters(script: str) -> list[str]:
    """Orden en que quedan las reglas: cada una se añade por delante de todas."""
    final: list[str] = []
    for line in script.splitlines():
        if "/ip firewall filter add" in line:
            assert "place-before=[:pick [/ip firewall filter find] 0]" in line
            final.insert(0, line.split("/ip firewall filter add ", 1)[1].split(" }", 1)[0])
    return final


def test_firewall_rules_go_to_the_top_in_order() -> None:
    final = _final_filters(render_config(BASE))
    assert [rule.split(" comment=")[0] for rule in final] == [
        'chain=input in-interface="remaket-isard" protocol=icmp action=accept',
        'chain=input in-interface="remaket-isard" action=drop',
        'chain=forward in-interface="remaket-isard" out-interface="bridge" connection-nat-state=dstnat action=accept',
        'chain=forward in-interface="bridge" out-interface="remaket-isard" '
        "connection-state=established,related action=accept",
        'chain=forward in-interface="remaket-isard" action=drop',
        'chain=forward out-interface="remaket-isard" action=drop',
        'chain=input in-interface="ether1" connection-state=established,related,untracked action=accept',
        'chain=input in-interface="ether1" protocol=icmp action=accept',
        'chain=input in-interface="ether1" action=drop',
    ]


def test_management_is_closed_from_the_centre_network_unless_allowed() -> None:
    script = render_config(replace(BASE, management_networks=("10.20.0.0/16", "10.0.2.2/32")))
    rules = [rule.split(" comment=")[0] for rule in _final_filters(script)]
    wan = [r for r in rules if 'in-interface="ether1"' in r]
    assert wan[2:] == [
        'chain=input in-interface="ether1" src-address=10.20.0.0/16 action=accept',
        'chain=input in-interface="ether1" src-address=10.0.2.2/32 action=accept',
        'chain=input in-interface="ether1" action=drop',
    ]
    with pytest.raises(ValueError):
        render_config(replace(BASE, management_networks=("10.0.0.0/8 action=accept",)))


def test_config_turns_off_unused_services() -> None:
    script = render_config(BASE)
    assert "/ip service set telnet,ftp,api,api-ssl disabled=yes" in script
    assert "/tool bandwidth-server set enabled=no" in script
    assert "/tool mac-server set allowed-interface-list=none" in script
    # WinBox, SSH y WebFig siguen (gestión in situ desde la LAN).
    assert "winbox" not in script and "www" not in script


def test_config_is_idempotent_and_never_touches_ether1() -> None:
    script = render_config(BASE)
    lines = script.splitlines()
    cleanup = [i for i, line in enumerate(lines) if line.startswith("/") and " remove [find where" in line]
    commands = [(i, line) for i, line in enumerate(lines) if line.startswith(("/ip", "/interface"))]
    first_add = next(i for i, line in commands if " add " in line)
    assert cleanup and max(cleanup) < first_add
    # Nada toca la dirección de ether1 ni su cliente DHCP (solo su cortafuegos de entrada).
    config_only = "\n".join(line for line in lines if not line.startswith("/system script set"))
    assert "dhcp-client" not in config_only
    assert all("/ip firewall filter add chain=input" in line for line in lines if "ether1" in line
               and not line.startswith("/system script set"))


def test_config_reinstalls_the_agent() -> None:
    script = render_config(BASE)
    assert '/system script set [find where name="remaket-heartbeat"] ' in script
    # Con la política reboot (para el reinicio remoto).
    assert 'policy=read,write,test,policy,sensitive,reboot source="' in script


def test_config_without_tunnel_only_sets_the_lan() -> None:
    script = render_config(replace(BASE, tunnel=None))
    assert "wireguard add" not in script
    assert "netmap" not in script and 'in-interface="remaket-isard"' not in script
    # El cortafuegos hacia la red del centro va siempre.
    assert 'in-interface="ether1" action=drop' in script
    assert 'address=192.168.88.1/24 interface="bridge"' in script


@pytest.mark.parametrize(
    "change",
    [
        {"lan_interface": 'bridge" ; /system reset-configuration'},
        {"router_ip": "10.9.9.9"},  # fuera de la subred local
        {"local_subnet": "192.168.0.0/16", "router_ip": "192.168.0.1"},  # distinto tamaño
        {"tunnel": replace(TUNNEL, endpoint_host='x" ; :put 1')},
        {"tunnel": replace(TUNNEL, private_key="no-es-clave")},
    ],
)
def test_config_rejects_invalid_values(change: dict) -> None:
    with pytest.raises(ValueError):
        render_config(replace(BASE, **change))


def test_version_changes_with_the_content() -> None:
    a = render_config(BASE)
    b = render_config(replace(BASE, local_subnet="192.168.0.0/24", router_ip="192.168.0.254"))
    assert version(a) == version(render_config(BASE))
    assert version(a) != version(b)
    assert len(version(a)) == 16


def test_config_owns_the_lan_address_and_dhcp() -> None:
    script = render_config(replace(BASE, dhcp_range=("192.168.88.100", "192.168.88.199")))
    lines = script.splitlines()
    # Las demás IP de la LAN (p. ej. la de fábrica si la subred cambia) se desactivan, no se borran:
    # así el agente puede deshacer la primera configuración.
    assert (
        '/ip address set [find where interface="bridge" and address!="192.168.88.1/24" and !dynamic] '
        "disabled=yes"
    ) in lines
    # Solo el DHCP de ReMaKET: el de fábrica se desactiva (no se borra).
    assert '/ip dhcp-server set [find where interface="bridge" and name!="remaket-dhcp"] disabled=yes' in lines
    assert '/ip pool add name=remaket-lan ranges=192.168.88.100-192.168.88.199 comment="remaket"' in lines
    # La red DHCP de fábrica (192.168.88.0/24) ya existe y RouterOS no admite otra igual: se usa esa.
    network = next(line for line in lines if "/ip dhcp-server network add" in line)
    assert network.startswith(':if ([:len [/ip dhcp-server network find where address="192.168.88.0/24"]] = 0)')
    assert 'add address=192.168.88.0/24 gateway=192.168.88.1 comment="remaket"' in network
    assert 'else={ /ip dhcp-server network set [find where address="192.168.88.0/24"] gateway=192.168.88.1 }' in network
    assert any(line.startswith('/ip dhcp-server add name=remaket-dhcp interface="bridge"') for line in lines)
    # Se limpia antes de volver a crearse.
    assert lines.index('/ip pool remove [find where name="remaket-lan"]') < lines.index(
        '/ip pool add name=remaket-lan ranges=192.168.88.100-192.168.88.199 comment="remaket"'
    )


def test_config_without_dhcp_only_disables_others() -> None:
    script = render_config(BASE)
    assert "dhcp-server set" in script and "disabled=yes" in script
    assert "/ip pool add" not in script and "dhcp-server add" not in script


def test_config_with_admin_password_sets_it() -> None:
    fake = "x" * 12 + "Y" * 4  # valor de prueba (no es una credencial)
    script = render_config(replace(BASE, admin_password=fake))
    assert f'/user set [find where name="admin"] password="{fake}"' in script
    with pytest.raises(ValueError):
        render_config(replace(BASE, admin_password='x" ; /system reset-configuration'))


def test_config_rejects_a_dhcp_range_outside_the_subnet() -> None:
    with pytest.raises(ValueError):
        render_config(replace(BASE, dhcp_range=("192.168.1.100", "192.168.1.199")))


def test_https_requests_check_the_certificate() -> None:
    # RouterOS no lo hace por defecto: sin esto, cualquiera en la red suplantaría a ReMaKET.
    agent = routeros.render_agent(api_url="https://remaket.example/api")
    fetches = agent.count("/tool fetch")
    assert fetches and agent.count("/tool fetch check-certificate=yes ") == fetches
    # Con http:// (desarrollo) RouterOS rechazaría la petición.
    assert "check-certificate" not in routeros.render_agent(api_url="http://10.0.2.2:3003/api")
    assert not PLACEHOLDER.search(agent)


def test_the_enrollment_command_checks_the_certificate(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import gateway_service

    monkeypatch.setattr(gateway_service.settings, "gateway_api_url", "https://remaket.example/api")
    assert gateway_service.enrollment_command("abc").startswith("/tool fetch check-certificate=yes url=")


def test_config_keeps_the_clock_in_sync() -> None:
    # Sin la hora correcta, el gateway no puede validar el certificado de ReMaKET.
    assert "/system ntp client set enabled=yes" in render_config(BASE)
