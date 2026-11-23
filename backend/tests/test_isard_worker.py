"""Tests del worker: vueltas, catálogo, barrido e incidencias de IsardVDI."""

import logging
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone

import pytest

from app.workers import isard as worker
from app.integrations.isard import IsardAuthError, IsardSettings, IsardUnavailable
from app.models import IsardCatalogTemplate, VmDeployment
from app.models.enums import Role
from tests.isard_fakes import FakeIsard
from tests.test_deployment_service import SETTINGS, Lab, lab  # noqa: F401
from tests.test_mockup_isard_template import _tpl


class Clock:
    """Reloj manual: ``now`` (fecha) y ``mono`` (segundos) avanzan a la vez."""

    def __init__(self) -> None:
        self.now = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)
        self.mono = 0.0

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)
        self.mono += seconds


@pytest.fixture()
def clock() -> Clock:
    return Clock()


@pytest.fixture()
def isard() -> FakeIsard:
    return FakeIsard()


def make_worker(db_session, isard, clock, settings: IsardSettings = SETTINGS) -> worker.Worker:
    return worker.Worker(
        lambda: nullcontext(db_session),
        isard,
        settings,
        clock=lambda: clock.now,
        monotonic=lambda: clock.mono,
    )


class TestTick:
    def test_ejecuta_un_ciclo_con_la_sesion_indicada(
        self, lab: Lab, db_session, isard, clock  # noqa: F811
    ) -> None:
        slot = lab.add_slot(clock.now + timedelta(minutes=5), clock.now + timedelta(hours=1))
        reservation = lab.reserve(lab.alice, slot)

        delay = make_worker(db_session, isard, clock).tick()

        assert delay == SETTINGS.poll_interval_seconds
        assert db_session.query(VmDeployment).filter_by(reservation_id=reservation.id).count() == 1

    def test_un_error_no_derriba_al_worker_y_queda_registrado(
        self, isard, clock, caplog: pytest.LogCaptureFixture
    ) -> None:
        def broken_factory():
            raise RuntimeError("base de datos caída")

        w = worker.Worker(broken_factory, isard, SETTINGS, clock=lambda: clock.now)
        with caplog.at_level(logging.ERROR, logger="remaket.isard_worker"):
            w.tick()  # no lanza

        assert "Fallo en el ciclo del worker" in caplog.text

    def test_la_contrasena_no_aparece_en_los_registros(
        self, isard, clock, caplog: pytest.LogCaptureFixture
    ) -> None:
        settings = IsardSettings(base_url="https://x", username="u", password="muy-secreta")
        w = worker.Worker(
            lambda: (_ for _ in ()).throw(RuntimeError("boom")), isard, settings
        )
        with caplog.at_level(logging.DEBUG):
            w.tick()
        assert "muy-secreta" not in caplog.text


class TestCatalogAndSweep:
    def test_copia_el_catalogo_y_lo_refresca_segun_el_intervalo(
        self, db_session, isard, clock
    ) -> None:
        isard.templates = [_tpl("t-1", "PLC")]
        w = make_worker(db_session, isard, clock)
        w.tick()
        assert [t.id for t in db_session.query(IsardCatalogTemplate).all()] == ["t-1"]

        isard.templates.append(_tpl("t-2", "CNC"))
        clock.advance(SETTINGS.catalog_interval_seconds - 1)
        w.tick()
        assert isard.count("list_templates") == 1

        clock.advance(1)
        w.tick()
        assert isard.count("list_templates") == 2
        assert db_session.query(IsardCatalogTemplate).count() == 2

    def test_barre_huerfanas_segun_el_intervalo(self, db_session, isard, clock) -> None:
        w = make_worker(db_session, isard, clock)
        w.tick()
        clock.advance(SETTINGS.poll_interval_seconds)
        w.tick()
        assert isard.count("list_deployments") == 1
        clock.advance(SETTINGS.sweep_interval_seconds)
        w.tick()
        assert isard.count("list_deployments") == 2


class TestOutage:
    @pytest.fixture()
    def admin(self, make_user):
        return make_user(email="admin@remaket.local", role=Role.ADMIN)

    def _admin_mail(self, sent: list[dict]) -> list[str]:
        return [m["subject"] for m in sent if m.get("to") == "admin@remaket.local"]

    @pytest.mark.parametrize("error", [IsardUnavailable("caído"), IsardAuthError("rechazado")])
    def test_espera_cada_vez_mas_sin_insistir_en_el_login(
        self, db_session, isard, clock, error
    ) -> None:
        isard.failures["list_templates"] = [error] * 10
        w = make_worker(db_session, isard, clock)
        delays = []
        for _ in range(4):
            delays.append(w.tick())
            clock.advance(delays[-1])
        assert delays == sorted(delays) and delays[0] > SETTINGS.poll_interval_seconds
        assert max(delays) <= worker._MAX_BACKOFF_SECONDS

    def test_avisa_a_la_administracion_una_vez_y_al_recuperarse(
        self, db_session, isard, clock, admin, _silence_email
    ) -> None:
        isard.failures["list_templates"] = [IsardUnavailable("conexión rechazada")] * 50
        w = make_worker(db_session, isard, clock)

        w.tick()
        assert self._admin_mail(_silence_email) == []  # una caída breve no avisa

        for _ in range(10):
            clock.advance(60)
            w.tick()
        [down] = self._admin_mail(_silence_email)
        assert "no está disponible" in down

        isard.failures["list_templates"] = []
        clock.advance(60)
        assert w.tick() == SETTINGS.poll_interval_seconds
        assert len(self._admin_mail(_silence_email)) == 2
        assert w.outage_since is None

    def test_una_caida_breve_no_avisa_al_recuperarse(
        self, db_session, isard, clock, admin, _silence_email
    ) -> None:
        isard.failures["list_templates"] = [IsardUnavailable("caído")]
        w = make_worker(db_session, isard, clock)
        w.tick()
        clock.advance(30)
        w.tick()
        assert self._admin_mail(_silence_email) == []


class TestDirectory:
    def test_una_vuelta_aplica_las_contrasenas_en_cola(
        self, db_session, isard, clock, make_center, make_user, monkeypatch
    ) -> None:
        from app.sealing import generate_keypair
        from app.services import linked_accounts

        public, private = generate_keypair(2048)
        settings = IsardSettings(
            **{**SETTINGS.model_dump(), "password_public_key": public, "password_private_key": private}
        )
        monkeypatch.setattr(linked_accounts, "get_isard_settings", lambda: settings)
        center = make_center(code="DIR")
        ana = make_user(email="ana@dir.eus", role=Role.TEACHER, training_center_id=center.id)
        linked_accounts.queue_password(db_session, ana, "Clave-2026!x")

        make_worker(db_session, isard, clock, settings).tick()

        assert isard.user("ana@dir.eus").password == "Clave-2026!x"

    def test_sin_nada_urgente_el_directorio_espera_a_su_intervalo(
        self, db_session, isard, clock
    ) -> None:
        w = make_worker(db_session, isard, clock)
        w.tick()
        calls = isard.count("list_users")
        clock.advance(SETTINGS.poll_interval_seconds)
        w.tick()
        assert isard.count("list_users") == calls
        clock.advance(SETTINGS.directory_interval_seconds)
        w.tick()
        assert isard.count("list_users") > calls
