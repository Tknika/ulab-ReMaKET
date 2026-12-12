"""Tests del paquete `app.mail` (transporte y layout) — Fase 2."""

import logging
import smtplib
import time
from datetime import datetime, timezone

import pytest

from app.config import Settings, settings

from app.mail.layout import (
    center_row,
    format_madrid,
    html_page,
    row,
    row_link,
    row_mailto,
    schedule_rows,
    table,
)
from app.mail import transport
from app.mail.transport import build_ics, build_message, build_message_with_ics, deliver
from app.services import notifications
from tests.smtp_fakes import FakeSmtpServer, fake_smtp


class TestFormatMadrid:
    def test_formatea_en_hora_de_madrid(self) -> None:
        # 2025-06-15 10:00 UTC = 12:00 en Madrid (CEST)
        dt = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        assert format_madrid(dt, "ES") == "15/06/2025 a las 12:00"

    def test_usa_la_preposicion_del_idioma(self) -> None:
        dt = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        assert "at" in format_madrid(dt, "EN")
        assert "orduetan" in format_madrid(dt, "EU")

    def test_acepta_datetime_sin_zona(self) -> None:
        dt = datetime(2025, 6, 15, 10, 0)
        assert format_madrid(dt, "ES") == "15/06/2025 a las 12:00"

    def test_locale_desconocido_usa_es(self) -> None:
        dt = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        assert "a las" in format_madrid(dt, "XX")


class TestHtmlPage:
    def test_envuelve_el_contenido(self) -> None:
        html = html_page("<p>Hola</p>")
        assert "<p>Hola</p>" in html
        assert "<html>" in html
        assert "Remaket" in html

    def test_respeta_el_ancho_maximo(self) -> None:
        assert "520px" in html_page("x", max_width="520px")


class TestTableAndRows:
    def test_row_incluye_etiqueta_y_valor(self) -> None:
        html = row("Inicio", "10:00")
        assert "Inicio" in html
        assert "10:00" in html

    def test_table_contiene_las_filas(self) -> None:
        html = table(row("A", "1"), row("B", "2"))
        assert "A" in html and "B" in html
        assert "<table" in html

    def test_row_link_genera_ancla(self) -> None:
        html = row_link("VM", "https://vm.local")
        assert 'href="https://vm.local"' in html

    def test_row_mailto_genera_enlace_de_correo(self) -> None:
        html = row_mailto("Email", "a@b.com")
        assert 'href="mailto:a@b.com"' in html

    def test_center_row_omite_si_no_hay_centro(self) -> None:
        assert center_row("Centro", None) == ""

    def test_center_row_incluye_el_nombre(self) -> None:
        assert "Mi Centro" in center_row("Centro", "Mi Centro")

    def test_schedule_rows_devuelve_dos_filas(self) -> None:
        start = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        end = datetime(2025, 6, 15, 11, 0, tzinfo=timezone.utc)
        start_row, end_row = schedule_rows("Inicio", "Fin", start, end, "ES")
        assert "Inicio" in start_row
        assert "Fin" in end_row


class TestBuildIcs:
    def test_genera_un_vcalendar_valido(self) -> None:
        start = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        end = datetime(2025, 6, 15, 11, 0, tzinfo=timezone.utc)
        ics = build_ics("res-1", "Maqueta", start, end)
        assert ics.startswith("BEGIN:VCALENDAR")
        assert ics.rstrip().endswith("END:VCALENDAR")
        assert "UID:res-1@remaket.local" in ics
        assert "DTSTART:20250615T100000Z" in ics
        assert "DTEND:20250615T110000Z" in ics

    def test_escapa_caracteres_especiales_del_nombre(self) -> None:
        start = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        ics = build_ics("r", "A; B, C", start, start)
        assert "A\\; B\\, C" in ics


class TestBuildMessage:
    def test_incluye_cabeceras_basicas(self) -> None:
        msg = build_message("a@b.com", "Asunto", "<p>Hola</p>")
        assert msg["Subject"] == "Asunto"
        assert msg["To"] == "a@b.com"

    def test_es_multipart_alternative(self) -> None:
        msg = build_message("a@b.com", "Asunto", "<p>Hola</p>")
        assert msg.get_content_type() == "multipart/alternative"


class TestBuildMessageWithIcs:
    def test_adjunta_el_ics(self) -> None:
        start = datetime(2025, 6, 15, 10, 0, tzinfo=timezone.utc)
        msg = build_message_with_ics(
            "a@b.com", "Asunto", "<p>Hola</p>", build_ics("r", "M", start, start)
        )
        assert msg.get_content_type() == "multipart/mixed"
        payloads = [p.get_content_type() for p in msg.get_payload()]
        assert "text/calendar" in payloads
        assert "text/html" in payloads


class TestSmtpConnection:
    def test_usa_la_configuracion_y_cierra_la_conexion(self, monkeypatch) -> None:
        from app.mail import transport

        calls: list[tuple] = []

        class FakeSMTP:
            def __init__(self, host: str, port: int, timeout: float) -> None:
                calls.append(("connect", host, port, timeout))

            def ehlo(self) -> None:
                calls.append(("ehlo",))

            def starttls(self) -> None:
                calls.append(("starttls",))

            def login(self, user: str, password: str) -> None:
                calls.append(("login", user))

            def quit(self) -> None:
                calls.append(("quit",))

        monkeypatch.setattr(transport, "_DeadlineSMTP", FakeSMTP)
        monkeypatch.setattr(transport.settings, "smtp_host", "relay")
        monkeypatch.setattr(transport.settings, "smtp_port", 587)
        monkeypatch.setattr(transport.settings, "smtp_user", "u")
        monkeypatch.setattr(transport.settings, "smtp_pass", "p")
        monkeypatch.setattr(transport.settings, "smtp_timeout_seconds", 7)

        with transport.smtp_connection():
            pass

        assert calls[0] == ("connect", "relay", 587, 7)
        assert ("starttls",) in calls
        assert ("login", "u") in calls
        assert calls[-1] == ("quit",)

    def test_cierra_la_conexion_sin_quit_si_falla(self, monkeypatch) -> None:
        from app.mail import transport

        calls: list[str] = []

        class FakeSMTP:
            def __init__(self, host: str, port: int, timeout: float) -> None:
                pass

            def ehlo(self) -> None:
                pass

            def quit(self) -> None:
                calls.append("quit")

            def close(self) -> None:
                calls.append("close")

        monkeypatch.setattr(transport, "_DeadlineSMTP", FakeSMTP)
        monkeypatch.setattr(transport.settings, "smtp_port", 1025)
        monkeypatch.setattr(transport.settings, "smtp_user", "")

        with pytest.raises(RuntimeError):
            with transport.smtp_connection():
                raise RuntimeError("boom")

        # Con el servidor colgado, un QUIT volvería a esperar.
        assert calls == ["close"]


# ── Plazo del envío SMTP ──────────────────────────────────────────────────────

SMTP_TIMEOUT = 0.5


def _point_smtp_to(monkeypatch: pytest.MonkeyPatch, server: FakeSmtpServer) -> None:
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", server.port)
    monkeypatch.setattr(settings, "smtp_user", "")
    monkeypatch.setattr(settings, "smtp_pass", "")
    monkeypatch.setattr(settings, "smtp_timeout_seconds", SMTP_TIMEOUT)


def _send() -> None:
    deliver(build_message("a@example.com", "Asunto", "<p>Hola</p>"), "a@example.com")


class TestSmtpTimeout:
    def test_el_plazo_por_defecto_es_de_10_segundos(self) -> None:
        assert Settings(_env_file=None).smtp_timeout_seconds == 10

    def test_entrega_con_un_servidor_que_responde(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with fake_smtp("ok") as server:
            _point_smtp_to(monkeypatch, server)
            _send()
        assert server.commands == ["EHLO", "MAIL", "RCPT", "DATA", "QUIT"]

    def test_un_servidor_que_no_responde_falla_al_vencer_el_plazo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        with fake_smtp("silent") as server:
            _point_smtp_to(monkeypatch, server)
            started = time.monotonic()
            # smtplib convierte el timeout de una respuesta en SMTPServerDisconnected.
            with pytest.raises((TimeoutError, smtplib.SMTPServerDisconnected)):
                _send()
            elapsed = time.monotonic() - started
        assert SMTP_TIMEOUT * 0.8 <= elapsed < SMTP_TIMEOUT + 0.5

    def test_el_plazo_es_de_toda_la_conversacion_y_no_de_cada_respuesta(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Cada respuesta llega antes del timeout, pero todas juntas lo superan.
        with fake_smtp("slow", delay=SMTP_TIMEOUT * 0.4) as server:
            _point_smtp_to(monkeypatch, server)
            started = time.monotonic()
            # smtplib convierte el timeout de una respuesta en SMTPServerDisconnected.
            with pytest.raises((TimeoutError, smtplib.SMTPServerDisconnected)):
                _send()
            elapsed = time.monotonic() - started
        assert elapsed < SMTP_TIMEOUT + 0.5

    def test_el_plazo_cubre_un_starttls_que_no_avanza(self) -> None:
        with fake_smtp("tls_hang") as server:
            started = time.monotonic()
            smtp = transport._DeadlineSMTP("127.0.0.1", server.port, timeout=SMTP_TIMEOUT)
            try:
                smtp.ehlo()
                with pytest.raises(TimeoutError):
                    smtp.starttls()
            finally:
                smtp.close()
            elapsed = time.monotonic() - started
        assert "STARTTLS" in server.commands
        assert elapsed < SMTP_TIMEOUT + 0.5

    def test_un_quit_sin_respuesta_no_convierte_el_envio_en_fallo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # El mensaje ya está aceptado: darlo por fallido haría reenviarlo.
        with fake_smtp("no_quit") as server:
            _point_smtp_to(monkeypatch, server)
            started = time.monotonic()
            _send()
            elapsed = time.monotonic() - started
        assert "DATA" in server.commands
        assert elapsed < SMTP_TIMEOUT + 0.5

    def test_safe_send_registra_el_fallo_sin_propagarlo(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        with fake_smtp("silent") as server:
            _point_smtp_to(monkeypatch, server)
            started = time.monotonic()
            with caplog.at_level(logging.ERROR, logger=notifications.logger.name):
                notifications._safe_send("prueba", _send)
            elapsed = time.monotonic() - started
        assert elapsed < SMTP_TIMEOUT + 0.5
        assert "Fallo al enviar el correo de 'prueba'" in caplog.text
        assert "TimeoutError" in caplog.text
