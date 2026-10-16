"""Tests del paquete `app.mail` (transporte y layout) — Fase 2."""

from datetime import datetime, timezone

import pytest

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
from app.mail.transport import build_ics, build_message, build_message_with_ics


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
            def __init__(self, host: str, port: int) -> None:
                calls.append(("connect", host, port))

            def ehlo(self) -> None:
                calls.append(("ehlo",))

            def starttls(self) -> None:
                calls.append(("starttls",))

            def login(self, user: str, password: str) -> None:
                calls.append(("login", user))

            def quit(self) -> None:
                calls.append(("quit",))

        monkeypatch.setattr(transport.smtplib, "SMTP", FakeSMTP)
        monkeypatch.setattr(transport.settings, "smtp_port", 587)
        monkeypatch.setattr(transport.settings, "smtp_user", "u")
        monkeypatch.setattr(transport.settings, "smtp_pass", "p")

        with transport.smtp_connection():
            pass

        assert ("starttls",) in calls
        assert ("login", "u") in calls
        assert calls[-1] == ("quit",)

    def test_cierra_la_conexion_aunque_falle(self, monkeypatch) -> None:
        from app.mail import transport

        calls: list[str] = []

        class FakeSMTP:
            def __init__(self, host: str, port: int) -> None:
                pass

            def ehlo(self) -> None:
                pass

            def quit(self) -> None:
                calls.append("quit")

        monkeypatch.setattr(transport.smtplib, "SMTP", FakeSMTP)
        monkeypatch.setattr(transport.settings, "smtp_port", 1025)
        monkeypatch.setattr(transport.settings, "smtp_user", "")

        with pytest.raises(RuntimeError):
            with transport.smtp_connection():
                raise RuntimeError("boom")

        assert calls == ["quit"]
