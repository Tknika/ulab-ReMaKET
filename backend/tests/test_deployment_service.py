"""Tests de la orquestación de máquinas virtuales (sin red ni IsardVDI real)."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.config import settings as app_settings
from app.integrations.isard import (
    IsardAuthError,
    IsardRequestError,
    IsardSettings,
    IsardUnavailable,
)
from app.models import AvailabilitySlot, Gateway, Reservation, VmDeployment
from app.models.enums import DeploymentStatus as S
from app.models.enums import ReservationStatus, Role
from app.services import deployment_service, notifications
from app.services.deployment_service import deployment_name, run_cycle, sweep_orphans
from app.services.email_service import send_email as real_send_email
from tests.isard_fakes import FakeIsard
from tests.smtp_fakes import fake_smtp

UTC = timezone.utc
START = datetime(2030, 1, 1, 10, 0, tzinfo=UTC)
END = START + timedelta(hours=1)
TICK = timedelta(seconds=10)

SETTINGS = IsardSettings(
    enabled=True,
    base_url="https://isard.test",
    username="svc",
    password="pw",
    lead_minutes=15,
    grace_minutes=15,
)


class Lab:
    """Una maqueta con plantilla, un profesor y dos alumnos."""

    def __init__(self, db: Session, make_center, make_user, make_slot) -> None:
        self.db = db
        center = make_center(code="LAB")
        self.teacher = make_user(
            email="teacher@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        self.alice = make_user(
            email="alice@remaket.local", first_name="Alice", training_center_id=center.id
        )
        self.bob = make_user(
            email="bob@remaket.local", first_name="Bob", training_center_id=center.id
        )
        self.mockup, self.slot = make_slot(
            training_center_id=center.id,
            created_by_id=self.teacher.id,
            starts_at=START,
            ends_at=END,
        )
        self.mockup.isard_template_id = "tpl-1"
        self.mockup.isard_user_id = "usr-maqueta"
        db.commit()

    def add_slot(self, starts_at: datetime, ends_at: datetime) -> AvailabilitySlot:
        slot = AvailabilitySlot(
            mockup_id=self.mockup.id, starts_at=starts_at, ends_at=ends_at, capacity=1
        )
        self.db.add(slot)
        self.db.commit()
        return slot

    def reserve(self, student, slot: AvailabilitySlot | None = None) -> Reservation:
        reservation = Reservation(
            mockup_id=self.mockup.id,
            slot_id=(slot or self.slot).id,
            student_id=student.id,
            status=ReservationStatus.CONFIRMED,
        )
        self.db.add(reservation)
        self.db.commit()
        return reservation

    def deployment(self, reservation: Reservation) -> VmDeployment | None:
        self.db.expire_all()
        return (
            self.db.query(VmDeployment)
            .filter(VmDeployment.reservation_id == reservation.id)
            .first()
        )


@pytest.fixture()
def lab(db_session, make_center, make_user, make_slot) -> Lab:
    return Lab(db_session, make_center, make_user, make_slot)


@pytest.fixture()
def isard() -> FakeIsard:
    return FakeIsard()


def drive(db: Session, isard: FakeIsard, start: datetime, cycles: int) -> datetime:
    """Ejecuta ``cycles`` ciclos separados 10 s y devuelve el último instante."""
    now = start
    for i in range(cycles):
        now = start + i * TICK
        run_cycle(db, isard, SETTINGS, now)
    return now


def transient() -> IsardRequestError:
    """Rechazo pasajero de una máquina concreta (p. ej. límite de peticiones)."""
    return IsardRequestError(429, "too_many_requests")


def emails(sent: list[dict]) -> list[dict]:
    """Correos de acceso a la máquina (los que llevan el enlace del visor)."""
    return [m for m in sent if "/vw/" in m.get("body", "")]


def subjects_to(sent: list[dict], address: str) -> list[str]:
    return [m["subject"] for m in sent if m.get("to") == address]


class TestProvisioning:
    def test_flujo_completo_hasta_estar_lista_y_avisar_al_alumno(
        self, lab: Lab, isard: FakeIsard, db_session: Session, _silence_email: list[dict]
    ) -> None:
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 6)

        dep = lab.deployment(reservation)
        assert dep.status == S.READY
        assert dep.isard_deployment_id is not None
        assert dep.provisioned_at is not None
        assert dep.access_notified_at is not None

        [machine] = isard.deployments.values()
        assert machine.name == deployment_name(reservation.id)
        assert machine.template_id == "tpl-1"
        assert machine.visible is True

        [mail] = emails(_silence_email)
        assert mail["to"] == "alice@remaket.local"
        assert "https://vdi.test/vw/token-" in mail["body"]
        assert f"/mockups/{lab.mockup.slug}" in mail["body"]

    def test_no_se_crea_antes_de_la_ventana(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=16), 3)
        assert lab.deployment(reservation) is None
        assert isard.deployments == {}

    def test_la_ventana_se_abre_a_los_15_minutos(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=15))
        assert lab.deployment(reservation) is not None

    def test_reserva_tardia_se_crea_al_instante(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START + timedelta(minutes=5))
        assert lab.deployment(reservation).status in (S.PROVISIONING, S.READY)
        assert len(isard.deployments) == 1

    def test_maqueta_sin_plantilla_no_genera_maquina(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        lab.mockup.isard_template_id = None
        db_session.commit()
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=10), 3)
        assert lab.deployment(reservation) is None

    def test_reserva_cancelada_antes_de_la_ventana_no_genera_maquina(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        drive(db_session, isard, START - timedelta(minutes=10), 3)
        assert lab.deployment(reservation) is None

    def test_franja_cancelada_no_genera_maquina(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        lab.slot.is_cancelled = True
        db_session.commit()
        drive(db_session, isard, START - timedelta(minutes=10), 3)
        assert lab.deployment(reservation) is None

    def test_el_registro_es_unico_por_reserva(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=10), 5)
        assert db_session.query(VmDeployment).filter_by(reservation_id=reservation.id).count() == 1
        assert isard.count("create_deployment") == 1

    def test_reutiliza_la_maquina_si_un_intento_anterior_no_llego_a_anotarla(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        existing = isard.create_deployment(deployment_name(reservation.id), "tpl-1")
        drive(db_session, isard, START - timedelta(minutes=10), 2)
        assert lab.deployment(reservation).isard_deployment_id == existing
        assert isard.count("create_deployment") == 1


class TestCancellation:
    def test_cancelada_mientras_estaba_pendiente_nunca_se_crea(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.failures["create_deployment"] = [transient()]
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        assert lab.deployment(reservation).status == S.PENDING

        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=9))

        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.deployments == {}

    def test_cancelada_con_la_maquina_lista_se_elimina_y_se_purga(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        assert lab.deployment(reservation).status == S.READY

        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        drive(db_session, isard, now + TICK, 8)

        dep = lab.deployment(reservation)
        assert dep.status == S.CLEANED
        assert dep.isard_deployment_id is None
        assert dep.cleaned_at is not None
        assert isard.deployments == {}
        assert isard.recycle_bin == []

    def test_se_revoca_el_acceso_antes_de_eliminar(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        drive(db_session, isard, now + TICK, 8)

        order = [m for m, _ in isard.calls if m in ("set_visible", "delete_deployment")]
        assert order.index("set_visible") < order.index("delete_deployment")
        assert (("set_visible", "dep-1:False")) in isard.calls

    def test_franja_cancelada_elimina_las_maquinas(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        lab.slot.is_cancelled = True
        db_session.commit()
        drive(db_session, isard, now + TICK, 8)
        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.deployments == {}


class TestCleanupTiming:
    def _ready(self, lab, isard, db_session, reservation) -> None:
        drive(db_session, isard, START - timedelta(minutes=14), 6)
        assert lab.deployment(reservation).status == S.READY

    def test_no_se_elimina_antes_de_que_termine(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END - timedelta(minutes=1), 3)
        assert lab.deployment(reservation).status == S.READY

    def test_se_conserva_durante_el_margen_si_nadie_la_necesita(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END + timedelta(minutes=14), 3)
        assert lab.deployment(reservation).status == S.READY
        assert len(isard.deployments) == 1

    def test_se_elimina_tras_el_margen(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END + timedelta(minutes=15), 8)
        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.deployments == {} and isard.recycle_bin == []

    def test_se_elimina_al_instante_si_otro_alumno_reserva_justo_despues(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        lab.reserve(lab.bob, lab.add_slot(END, END + timedelta(hours=1)))
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END, 8)
        assert lab.deployment(reservation).status == S.CLEANED

    def test_otro_alumno_pero_mas_alla_del_margen_no_adelanta_la_limpieza(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        lab.reserve(lab.bob, lab.add_slot(END + timedelta(minutes=30), END + timedelta(hours=2)))
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END + timedelta(minutes=5), 3)
        assert lab.deployment(reservation).status == S.READY

    def test_el_mismo_alumno_no_adelanta_la_limpieza(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        lab.reserve(lab.alice, lab.add_slot(END, END + timedelta(hours=1)))
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END + timedelta(minutes=5), 3)
        assert lab.deployment(reservation).status == S.READY

    def test_una_reserva_cancelada_del_siguiente_no_adelanta_la_limpieza(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        follower = lab.reserve(lab.bob, lab.add_slot(END, END + timedelta(hours=1)))
        follower.status = ReservationStatus.CANCELLED
        db_session.commit()
        self._ready(lab, isard, db_session, reservation)
        drive(db_session, isard, END + timedelta(minutes=5), 3)
        assert lab.deployment(reservation).status == S.READY

    def test_la_misma_franja_con_aforo_no_adelanta_la_limpieza(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        # Otro alumno en la misma franja es concurrente, no consecutivo.
        reservation = lab.reserve(lab.alice)
        lab.reserve(lab.bob)
        drive(db_session, isard, START - timedelta(minutes=14), 6)
        drive(db_session, isard, END + timedelta(minutes=5), 3)
        assert lab.deployment(reservation).status == S.READY


class TestFailures:
    def test_un_fallo_transitorio_se_reintenta_con_espera(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.failures["create_deployment"] = [transient()]
        t0 = START - timedelta(minutes=10)

        run_cycle(db_session, isard, SETTINGS, t0)
        dep = lab.deployment(reservation)
        assert dep.status == S.PENDING
        assert dep.attempts == 1
        assert "too_many_requests" in dep.last_error
        assert dep.next_attempt_at is not None

        # Antes de la espera no se vuelve a intentar
        run_cycle(db_session, isard, SETTINGS, t0 + timedelta(seconds=5))
        assert isard.count("create_deployment") == 1

        run_cycle(db_session, isard, SETTINGS, t0 + timedelta(seconds=30))
        assert lab.deployment(reservation).status == S.PROVISIONING

    def test_un_rechazo_de_isard_deja_la_reserva_en_fallida_sin_reintentos(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.rejected_names.add(deployment_name(reservation.id))
        drive(db_session, isard, START - timedelta(minutes=10), 3)

        dep = lab.deployment(reservation)
        assert dep.status == S.FAILED
        assert "bad_request" in dep.last_error
        assert isard.count("create_deployment") == 1
        assert isard.deployments == {}

    def test_un_fallo_no_bloquea_a_las_demas_reservas(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        rejected = lab.reserve(lab.alice)
        other = lab.reserve(lab.bob)
        isard.rejected_names.add(deployment_name(rejected.id))
        drive(db_session, isard, START - timedelta(minutes=14), 6)

        assert lab.deployment(rejected).status == S.FAILED
        assert lab.deployment(other).status == S.READY

    def test_si_la_maquina_falla_al_arrancar_se_limpia_y_queda_fallida(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        for machine in isard.deployments.values():
            machine.status = "Failed"
        drive(db_session, isard, START - timedelta(minutes=9), 8)

        dep = lab.deployment(reservation)
        assert dep.status == S.FAILED
        assert dep.isard_deployment_id is None
        assert "arrancar" in dep.last_error
        assert isard.deployments == {} and isard.recycle_bin == []

    def test_si_no_esta_lista_al_terminar_la_reserva_falla_y_se_limpia(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        assert lab.deployment(reservation).status == S.PROVISIONING

        # La máquina no llega a estar lista antes de que termine la franja
        drive(db_session, isard, END + timedelta(minutes=1), 8)

        dep = lab.deployment(reservation)
        assert dep.status == S.FAILED
        assert "terminar la reserva" in dep.last_error
        assert dep.isard_deployment_id is None
        assert isard.deployments == {} and isard.recycle_bin == []

    def test_la_limpieza_se_reanuda_si_falla_a_mitad(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        isard.failures["delete_deployment"] = [transient()]

        # 1ª vuelta: se oculta y se para; 2ª: falla el borrado; 3ª: en espera.
        now = drive(db_session, isard, now + TICK, 3)
        dep = lab.deployment(reservation)
        assert dep.status == S.CLEANING
        assert dep.attempts >= 1 and "Limpieza" in dep.last_error

        drive(db_session, isard, now + timedelta(minutes=2), 6)
        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.deployments == {} and isard.recycle_bin == []

    def test_la_limpieza_espera_a_que_la_maquina_este_parada(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()

        run_cycle(db_session, isard, SETTINGS, now + TICK)
        # Primera pasada: se oculta y se para; todavía no se elimina
        assert ("set_visible", "dep-1:False") in isard.calls
        assert isard.count("delete_deployment") == 0
        assert lab.deployment(reservation).status == S.CLEANING

        drive(db_session, isard, now + 2 * TICK, 5)
        assert isard.count("delete_deployment") == 1
        assert isard.count("stop_deployment") == 0  # no se insiste mientras se apaga


class TestNotification:
    def test_si_falla_el_correo_la_maquina_sigue_lista_y_se_reintenta(
        self, lab: Lab, isard: FakeIsard, db_session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reservation = lab.reserve(lab.alice)
        attempts: list[str] = []

        def flaky(**kwargs) -> None:
            attempts.append(kwargs["to"])
            if len(attempts) == 1:
                raise OSError("SMTP caído")

        monkeypatch.setattr(notifications, "send_vm_ready_email", flaky)
        t0 = START - timedelta(minutes=14)
        drive(db_session, isard, t0, 5)

        dep = lab.deployment(reservation)
        assert dep.status == S.READY
        assert dep.access_notified_at is None
        assert dep.notify_attempts == 1
        assert "SMTP" in dep.last_error

        drive(db_session, isard, t0 + timedelta(minutes=2), 2)
        dep = lab.deployment(reservation)
        assert dep.access_notified_at is not None
        assert len(attempts) == 2
        # Reintentar el correo no crea otra máquina
        assert isard.count("create_deployment") == 1

    def test_un_relay_que_no_responde_no_detiene_el_ciclo(
        self, lab: Lab, isard: FakeIsard, db_session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Transporte SMTP real contra un servidor que acepta y no contesta.
        alice = lab.reserve(lab.alice)
        bob = lab.reserve(lab.bob)
        t0 = START - timedelta(minutes=14)
        monkeypatch.setattr(app_settings, "smtp_host", "127.0.0.1")
        monkeypatch.setattr(app_settings, "smtp_user", "")
        monkeypatch.setattr(app_settings, "smtp_timeout_seconds", 0.3)
        monkeypatch.setattr("app.services.email_service.send_email", real_send_email)

        with fake_smtp("silent") as relay:
            monkeypatch.setattr(app_settings, "smtp_port", relay.port)
            started = time.monotonic()
            drive(db_session, isard, t0, 5)
            elapsed = time.monotonic() - started

        # Cada correo agota su plazo y el ciclo sigue con la siguiente máquina.
        assert elapsed < 5
        for reservation in (alice, bob):
            dep = lab.deployment(reservation)
            assert dep.status == S.READY
            assert dep.access_url is not None
            assert dep.access_notified_at is None
            assert dep.notify_attempts == 1
            assert "timed out" in dep.last_error

        # Con el relay de vuelta, el siguiente intento entrega el enlace.
        with fake_smtp("ok") as relay:
            monkeypatch.setattr(app_settings, "smtp_port", relay.port)
            drive(db_session, isard, t0 + timedelta(minutes=2), 2)
        assert lab.deployment(alice).access_notified_at is not None
        assert lab.deployment(bob).access_notified_at is not None
        assert isard.count("create_deployment") == 2

    def test_el_correo_se_envia_una_sola_vez(
        self, lab: Lab, isard: FakeIsard, db_session: Session, _silence_email: list[dict]
    ) -> None:
        lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 12)
        assert len(emails(_silence_email)) == 1

    def test_deja_de_reintentar_tras_el_maximo_de_intentos(
        self, lab: Lab, isard: FakeIsard, db_session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reservation = lab.reserve(lab.alice)
        calls: list[int] = []

        def always_fails(**kwargs) -> None:
            calls.append(1)
            raise OSError("SMTP caído")

        monkeypatch.setattr(notifications, "send_vm_ready_email", always_fails)
        drive(db_session, isard, START - timedelta(minutes=14), 5)
        for i in range(1, 12):
            run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10) + i * timedelta(minutes=1))

        assert len(calls) == deployment_service._MAX_NOTIFY_ATTEMPTS
        assert lab.deployment(reservation).status == S.READY

    def test_el_enlace_se_guarda_solo_mientras_dura_el_acceso(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 6)
        assert lab.deployment(reservation).access_url.startswith("https://vdi.test/vw/token-")

        drive(db_session, isard, END + timedelta(minutes=15), 8)  # fin del acceso
        dep = lab.deployment(reservation)
        assert dep.status == S.CLEANED and dep.access_url is None

    def test_cancelar_borra_el_enlace_en_cuanto_se_corta_el_acceso(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        isard.failures["set_visible"] = [transient()]  # la limpieza aún no puede terminar
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        run_cycle(db_session, isard, SETTINGS, now + TICK)
        dep = lab.deployment(reservation)
        assert dep.status == S.CLEANING and dep.access_url is None

    def test_si_falla_el_correo_el_enlace_ya_esta_en_remaket_y_no_se_vuelve_a_pedir(
        self, lab: Lab, isard: FakeIsard, db_session: Session, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reservation = lab.reserve(lab.alice)
        sent: list[str] = []

        def flaky(**kwargs) -> None:
            if not sent:
                sent.append("fallo")
                raise OSError("SMTP caído")
            sent.append(kwargs["vm_url"])

        monkeypatch.setattr(notifications, "send_vm_ready_email", flaky)
        t0 = START - timedelta(minutes=14)
        drive(db_session, isard, t0, 5)
        dep = lab.deployment(reservation)
        assert dep.access_url is not None and dep.access_notified_at is None

        drive(db_session, isard, t0 + timedelta(minutes=2), 2)
        assert sent[1] == lab.deployment(reservation).access_url
        assert isard.count("get_viewer_token") == 1


class TestIdempotence:
    def test_ciclos_repetidos_no_alteran_una_maquina_lista(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        calls_before = len(isard.calls)
        run_cycle(db_session, isard, SETTINGS, now + TICK)
        run_cycle(db_session, isard, SETTINGS, now + 2 * TICK)
        assert lab.deployment(reservation).status == S.READY
        assert isard.count("create_deployment") == 1
        assert isard.count("delete_deployment") == 0
        # Sin trabajo pendiente no hay llamadas innecesarias a IsardVDI
        assert len(isard.calls) == calls_before

    def test_el_nombre_es_determinista(self) -> None:
        assert deployment_name("abc") == "remaket-abc"
        assert len(deployment_name("0" * 36)) <= 50


class TestAccessWindow:
    """La maqueta física es de un alumno cada vez (vm_schedule)."""

    def test_si_la_maqueta_esta_libre_el_acceso_se_abre_con_antelacion(
        self, lab: Lab, isard: FakeIsard, db_session: Session, _silence_email: list[dict]
    ) -> None:
        lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 6)
        assert len(emails(_silence_email)) == 1

    def test_con_otro_alumno_antes_el_acceso_espera_a_que_termine_su_franja(
        self, lab: Lab, isard: FakeIsard, db_session: Session, _silence_email: list[dict]
    ) -> None:
        # Alice de 10:00 a 11:00 y Bob de 11:00 a 12:00.
        lab.reserve(lab.alice)
        bob = lab.reserve(lab.bob, lab.add_slot(END, END + timedelta(hours=1)))

        drive(db_session, isard, END - timedelta(minutes=14), 12)
        dep = lab.deployment(bob)
        assert dep.status == S.READY  # preparada sin esperas...
        assert dep.access_notified_at is None  # ...pero aún sin acceso
        machine = isard.deployments[dep.isard_deployment_id]
        assert machine.visible is False
        assert subjects_to(_silence_email, "bob@remaket.local") == []

        drive(db_session, isard, END, 3)
        assert lab.deployment(bob).access_notified_at is not None
        assert machine.visible is True
        assert [m["to"] for m in emails(_silence_email)] == [
            "alice@remaket.local",
            "bob@remaket.local",
        ]

    def test_el_anterior_pierde_el_acceso_cuando_empieza_el_siguiente(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        alice = lab.reserve(lab.alice)
        lab.reserve(lab.bob, lab.add_slot(END + timedelta(minutes=10), END + timedelta(hours=1)))
        drive(db_session, isard, START - timedelta(minutes=14), 6)

        drive(db_session, isard, END + timedelta(minutes=9), 2)
        assert lab.deployment(alice).status == S.READY  # aún dentro del margen

        drive(db_session, isard, END + timedelta(minutes=10), 8)
        assert lab.deployment(alice).status == S.CLEANED
        # El acceso se corta ocultando la máquina (su enlace deja de valer).
        assert any(m == "set_visible" and a.endswith(":False") for m, a in isard.calls)

    def test_el_mismo_alumno_en_franjas_seguidas_no_se_espera_a_si_mismo(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        lab.reserve(lab.alice)
        second = lab.reserve(lab.alice, lab.add_slot(END, END + timedelta(hours=1)))
        drive(db_session, isard, END - timedelta(minutes=14), 8)
        assert lab.deployment(second).access_notified_at is not None


class TestGlobalFailures:
    @pytest.mark.parametrize("error", [IsardUnavailable("caído"), IsardAuthError("rechazado")])
    def test_aborta_el_ciclo_sin_gastar_reintentos_de_las_maquinas(
        self, lab: Lab, isard: FakeIsard, db_session: Session, error
    ) -> None:
        first = lab.reserve(lab.alice)
        second = lab.reserve(lab.bob)
        isard.failures["create_deployment"] = [error]

        with pytest.raises(type(error)):
            run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))

        assert isard.count("create_deployment") == 1  # la segunda ni se intenta
        for reservation in (first, second):
            dep = lab.deployment(reservation)
            assert (dep.status, dep.attempts, dep.next_attempt_at) == (S.PENDING, 0, None)

        drive(db_session, isard, START - timedelta(minutes=9), 6)
        assert lab.deployment(first).status == S.READY

    def test_tras_una_caida_larga_se_sigue_preparando_si_la_franja_no_ha_terminado(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.failures["create_deployment"] = [IsardUnavailable("caído")]
        with pytest.raises(IsardUnavailable):
            run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        # IsardVDI vuelve 30 minutos después del inicio.
        drive(db_session, isard, START + timedelta(minutes=30), 6)
        assert lab.deployment(reservation).status == S.READY


class TestProvisionTimeout:
    def test_si_no_arranca_a_tiempo_se_da_por_fallida_y_se_limpia(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        for machine in isard.deployments.values():
            machine.status = "Starting"
        isard.get_deployment_state = _stuck(isard)  # se queda arrancando

        drive(db_session, isard, START - timedelta(minutes=1), 3)
        assert lab.deployment(reservation).status == S.PROVISIONING

        drive(db_session, isard, START, 8)  # 10 minutos después de pedirla
        dep = lab.deployment(reservation)
        assert dep.status == S.FAILED
        assert "tiempo previsto" in dep.last_error

    def test_un_rechazo_pasajero_se_reintenta_hasta_el_limite_y_luego_falla(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.failures["create_deployment"] = [transient() for _ in range(100)]
        drive(db_session, isard, START - timedelta(minutes=10), 3)
        assert lab.deployment(reservation).status == S.PENDING

        run_cycle(db_session, isard, SETTINGS, START + timedelta(minutes=11))
        assert lab.deployment(reservation).status == S.FAILED


def _stuck(isard: FakeIsard):
    original = isard.get_deployment_state

    def get_state(deployment_id: str):
        state = original(deployment_id)
        isard.deployments[deployment_id].status = "Starting"
        return state

    return get_state


class TestFailureNotifications:
    @pytest.fixture()
    def admin(self, make_user):
        return make_user(email="admin@remaket.local", role=Role.ADMIN)

    def test_una_maquina_fallida_avisa_una_vez_al_alumno_al_profesorado_y_a_la_administracion(
        self, lab: Lab, isard: FakeIsard, db_session: Session, admin, _silence_email
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.rejected_names.add(deployment_name(reservation.id))
        drive(db_session, isard, START - timedelta(minutes=10), 5)

        assert lab.deployment(reservation).failure_notified_at is not None
        [student] = [m for m in _silence_email if m.get("to") == "alice@remaket.local"]
        [teacher] = [m for m in _silence_email if m.get("to") == "teacher@remaket.local"]
        [admin_mail] = [m for m in _silence_email if m.get("to") == "admin@remaket.local"]
        # El detalle técnico solo llega a la administración.
        assert "bad_request" not in student["body"]
        assert "bad_request" not in teacher["body"]
        assert "bad_request" in admin_mail["body"]

    def test_el_detalle_tecnico_se_escapa_en_el_correo(
        self, lab: Lab, isard: FakeIsard, db_session: Session, admin, _silence_email
    ) -> None:
        reservation = lab.reserve(lab.alice)
        isard.failures["create_deployment"] = [IsardRequestError(400, "<script>x</script>")]
        drive(db_session, isard, START - timedelta(minutes=10), 2)
        assert lab.deployment(reservation).status == S.FAILED
        [admin_mail] = [m for m in _silence_email if m.get("to") == "admin@remaket.local"]
        assert "<script>" not in admin_mail["body"]

    def test_si_no_se_puede_entregar_el_acceso_se_avisa_al_profesorado(
        self,
        lab: Lab,
        isard: FakeIsard,
        db_session: Session,
        admin,
        _silence_email,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        reservation = lab.reserve(lab.alice)

        def always_fails(**kwargs) -> None:
            raise OSError("SMTP caído")

        monkeypatch.setattr(notifications, "send_vm_ready_email", always_fails)
        drive(db_session, isard, START - timedelta(minutes=14), 5)
        for i in range(1, 12):
            run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10) + i * timedelta(minutes=1))

        assert lab.deployment(reservation).failure_notified_at is not None
        assert len(subjects_to(_silence_email, "teacher@remaket.local")) == 1
        assert len(subjects_to(_silence_email, "admin@remaket.local")) == 1
        assert subjects_to(_silence_email, "alice@remaket.local") == []


class TestSweep:
    def test_elimina_maquinas_de_remaket_que_nadie_reclama(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        orphan = isard.create_deployment(deployment_name("0" * 8 + "-0000-0000-0000-" + "0" * 12), "tpl-1")
        isard.deployments[orphan].status = "Stopped"
        assert sweep_orphans(db_session, isard, SETTINGS, START) == 1
        assert isard.deployments == {} and isard.recycle_bin == []

    def test_una_huerfana_encendida_se_para_y_se_elimina_en_el_siguiente_barrido(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        orphan = isard.create_deployment(deployment_name("1" * 8 + "-1111-1111-1111-" + "1" * 12), "tpl-1")
        isard.deployments[orphan].status = "Started"
        assert sweep_orphans(db_session, isard, SETTINGS, START) == 0
        assert isard.deployments[orphan].visible is False  # oculta: su enlace ya no vale
        assert ("set_visible", f"{orphan}:False") in isard.calls
        assert sweep_orphans(db_session, isard, SETTINGS, START) == 1
        assert isard.deployments == {}

    def test_respeta_las_maquinas_en_uso_y_las_ajenas(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 6)
        foreign = isard.create_deployment("Curso de redes", "tpl-x")

        assert sweep_orphans(db_session, isard, SETTINGS, START) == 0
        assert set(isard.deployments) == {lab.deployment(reservation).isard_deployment_id, foreign}

    def test_respeta_la_maquina_que_se_esta_creando(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        db_session.add(VmDeployment(reservation_id=reservation.id, status=S.PENDING))
        db_session.commit()
        isard.create_deployment(deployment_name(reservation.id), "tpl-1")
        assert sweep_orphans(db_session, isard, SETTINGS, START) == 0
        assert len(isard.deployments) == 1

    def test_elimina_la_maquina_de_una_reserva_ya_limpiada(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        db_session.add(VmDeployment(reservation_id=reservation.id, status=S.CLEANED))
        db_session.commit()
        leftover = isard.create_deployment(deployment_name(reservation.id), "tpl-1")
        isard.deployments[leftover].status = "Stopped"
        assert sweep_orphans(db_session, isard, SETTINGS, START) == 1
        assert isard.deployments == {}


class TestRevocation:
    """El acceso lo corta ocultar la máquina: visible, su enlace la rearranca."""

    def test_si_no_se_puede_ocultar_no_se_elimina_y_se_reintenta(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        now = drive(db_session, isard, START - timedelta(minutes=14), 6)
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        isard.failures["set_visible"] = [transient()]

        run_cycle(db_session, isard, SETTINGS, now + TICK)
        dep = lab.deployment(reservation)
        assert dep.status == S.CLEANING
        assert isard.count("delete_deployment") == 0
        [machine] = isard.deployments.values()
        assert machine.visible is True and machine.status == "Started"

        drive(db_session, isard, now + timedelta(minutes=1), 6)
        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.deployments == {}

    def test_una_maquina_ya_oculta_y_parada_se_elimina_sin_mas_llamadas(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=10))
        [machine] = isard.deployments.values()
        machine.status = "Stopped"  # creada y aún sin arrancar
        reservation.status = ReservationStatus.CANCELLED
        db_session.commit()
        calls_before = isard.count("set_visible")
        drive(db_session, isard, START - timedelta(minutes=9), 4)
        assert lab.deployment(reservation).status == S.CLEANED
        assert isard.count("set_visible") == calls_before


class TestMockupOwner:
    def test_la_maquina_es_del_usuario_de_la_maqueta(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 2)
        [machine] = isard.deployments.values()
        assert machine.owner_id == "usr-maqueta"

    def test_espera_a_que_el_grupo_del_gateway_este_al_dia(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        # IsardVDI aplica el permiso de la VPN al arrancar la máquina: sin él, la
        # máquina no llegaría a la maqueta en toda la sesión.
        gateway = Gateway(name="hex-01", mockup_id=lab.mockup.id)
        db_session.add(gateway)
        db_session.commit()
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=14))
        dep = lab.deployment(reservation)
        assert dep.status == S.PENDING and "gateway" in dep.last_error
        assert isard.deployments == {}

        gateway.isard_group_id = "grp-1"
        gateway.isard_member_id = "usr-maqueta"  # el directorio lo pone al día
        db_session.commit()
        drive(db_session, isard, START - timedelta(minutes=13), 6)
        assert lab.deployment(reservation).status == S.READY

    def test_sin_el_grupo_del_gateway_al_dia_crea_la_maquina_al_empezar(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        db_session.add(Gateway(name="hex-01", mockup_id=lab.mockup.id))
        db_session.commit()
        reservation = lab.reserve(lab.alice)
        drive(db_session, isard, START - timedelta(minutes=14), 3)
        assert isard.deployments == {}
        # Al empezar la franja, mejor la máquina sin acceso a la maqueta que sin máquina.
        drive(db_session, isard, START, 6)
        assert lab.deployment(reservation).status == S.READY

    def test_sin_usuario_de_maqueta_espera_y_luego_crea(
        self, lab: Lab, isard: FakeIsard, db_session: Session
    ) -> None:
        lab.mockup.isard_user_id = None
        db_session.commit()
        reservation = lab.reserve(lab.alice)
        run_cycle(db_session, isard, SETTINGS, START - timedelta(minutes=14))
        dep = lab.deployment(reservation)
        assert dep.status == S.PENDING and "usuario" in dep.last_error
        assert isard.deployments == {}

        lab.mockup.isard_user_id = "usr-maqueta"  # el directorio lo crea
        db_session.commit()
        drive(db_session, isard, START - timedelta(minutes=13), 6)
        assert lab.deployment(reservation).status == S.READY
