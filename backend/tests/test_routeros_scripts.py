"""Scripts de RouterOS que genera ReMaKET para los gateways."""

import re

import pytest

from app.integrations import routeros

PLACEHOLDER = re.compile(r"\{\{[A-Z_]+\}\}")
SECRET = "s3cr3t-Token_" + "x" * 30


def test_agent_carries_url_secret_and_version() -> None:
    agent = routeros.render_agent(api_url="https://remaket.example/api/", secret=SECRET)

    assert ':local url "https://remaket.example/api/gateways/heartbeat"' in agent
    assert f':local secret "{SECRET}"' in agent
    assert f'"agent-version"={routeros.AGENT_VERSION}' in agent
    assert not PLACEHOLDER.search(agent)


@pytest.mark.parametrize(
    "url",
    ['https://x/api" ; /system reset-configuration', "https://x/$secret", "ftp://x", "https://x/a b"],
)
def test_agent_rejects_urls_that_could_break_the_script(url: str) -> None:
    with pytest.raises(ValueError):
        routeros.render_agent(api_url=url, secret=SECRET)


@pytest.mark.parametrize("secret", ["corto", 'x" ; :put 1' + "x" * 32, "a,b" + "x" * 32])
def test_agent_rejects_unsafe_secrets(secret: str) -> None:
    with pytest.raises(ValueError):
        routeros.render_agent(api_url="https://x/api", secret=secret)


def test_enrollment_embeds_the_agent_as_one_escaped_string() -> None:
    script = routeros.render_enrollment(
        api_url="https://remaket.example/api",
        secret=SECRET,
        interval_seconds=60,
    )

    add = next(line for line in script.splitlines() if line.startswith("/system script add"))
    source = add.split('source="', 1)[1]
    assert source.endswith('"')
    body = source[:-1]
    # Todo el agente va en una sola línea, con comillas y variables escapadas.
    assert "\\n" in body and "\n" not in body
    assert '\\"https://remaket.example/api/gateways/heartbeat\\"' in body
    assert "\\$secret" in body
    # Sin comillas sin escapar que cierren la cadena antes de tiempo.
    unescaped = [i for i, c in enumerate(body) if c == '"' and body[i - 1] != "\\"]
    assert unescaped == []
    assert "interval=60s" in script
    assert not PLACEHOLDER.search(script)


def test_quote_escapes_routeros_specials() -> None:
    assert routeros.quote('a"b$c?d\\e\nf') == 'a\\"b\\$c\\?d\\\\e\\nf'


def test_https_requests_check_the_certificate() -> None:
    # RouterOS no lo hace por defecto: sin esto, cualquiera en la red suplantaría a ReMaKET.
    agent = routeros.render_agent(api_url="https://remaket.example/api", secret=SECRET)
    fetches = agent.count("/tool fetch")
    assert fetches and agent.count("/tool fetch check-certificate=yes ") == fetches
    # Con http:// (desarrollo) RouterOS rechazaría la petición.
    assert "check-certificate" not in routeros.render_agent(api_url="http://10.0.2.2:3003/api", secret=SECRET)
    assert not PLACEHOLDER.search(agent)


def test_the_enrollment_command_checks_the_certificate(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import gateway_service

    monkeypatch.setattr(gateway_service.settings, "gateway_api_url", "https://remaket.example/api")
    assert gateway_service.enrollment_command("abc").startswith("/tool fetch check-certificate=yes url=")
