"""Estado de la máquina de cada reserva y enlace de acceso en ReMaKET."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.models import Reservation, VmDeployment
from app.models.enums import DeploymentStatus as S
from app.models.enums import ReservationStatus, Role

URL = "https://isard.example.org/vw/token-abc"


class Setup:
    def __init__(self, db, make_center, make_user, make_slot):
        self.db = db
        self.center = make_center(code="VMA")
        self.teacher = make_user(email="profe@vma.eus", role=Role.TEACHER, training_center_id=self.center.id)
        self.student = make_user(email="alumno@vma.eus", training_center_id=self.center.id)
        self.starts = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(hours=2)
        self.mockup, self.slot = make_slot(
            training_center_id=self.center.id, created_by_id=self.teacher.id,
            starts_at=self.starts, ends_at=self.starts + timedelta(hours=1),
        )
        self.mockup.isard_template_id = "tpl-1"
        self.reservation = Reservation(
            mockup_id=self.mockup.id, slot_id=self.slot.id, student_id=self.student.id,
            status=ReservationStatus.CONFIRMED,
        )
        db.add(self.reservation)
        db.commit()

    def deployment(self, status: S, access_url: str | None = None) -> None:
        self.db.add(VmDeployment(reservation_id=self.reservation.id, status=status, access_url=access_url))
        self.db.commit()


@pytest.fixture()
def setup(db_session, make_center, make_user, make_slot) -> Setup:
    return Setup(db_session, make_center, make_user, make_slot)


def student_vm(client: TestClient, setup: Setup, auth_headers) -> dict | None:
    [row] = client.get("/reservations/me", headers=auth_headers(setup.student)).json()
    return row["vm"]


def teacher_vm(client: TestClient, setup: Setup, auth_headers) -> dict | None:
    [row] = client.get("/reservations/teacher", headers=auth_headers(setup.teacher)).json()
    return row["vm"]


def test_sin_plantilla_no_hay_maquina(client, setup, auth_headers, db_session) -> None:
    setup.mockup.isard_template_id = None
    db_session.commit()
    assert student_vm(client, setup, auth_headers) is None


def test_antes_de_prepararse_dice_desde_cuando_estara_disponible(client, setup, auth_headers) -> None:
    vm = student_vm(client, setup, auth_headers)
    assert vm["status"] == "scheduled" and vm["access_url"] is None
    assert datetime.fromisoformat(vm["access_from"]) == setup.starts - timedelta(minutes=15)


def started_slot(setup: Setup, db_session) -> None:
    """La franja empezó hace 7 minutos: se reserva ya empezada."""
    starts = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=7)
    setup.slot.starts_at, setup.slot.ends_at = starts, starts + timedelta(minutes=30)
    db_session.commit()


def test_al_reservar_una_franja_empezada_no_anuncia_una_hora_pasada(
    client, setup, auth_headers, db_session
) -> None:
    started_slot(setup, db_session)
    assert student_vm(client, setup, auth_headers) == {
        "status": "preparing", "access_url": None, "access_from": None,
    }


@pytest.mark.parametrize("status,expected", [(S.PENDING, "preparing"), (S.READY, "waiting")])
def test_con_la_hora_de_acceso_ya_pasada_no_la_anuncia(
    client, setup, auth_headers, db_session, status, expected
) -> None:
    started_slot(setup, db_session)
    setup.deployment(status)
    vm = student_vm(client, setup, auth_headers)
    assert (vm["status"], vm["access_from"]) == (expected, None)


@pytest.mark.parametrize(
    "status,expected", [(S.PENDING, "preparing"), (S.PROVISIONING, "preparing"), (S.FAILED, "failed"),
                        (S.CLEANING, "ended"), (S.CLEANED, "ended")],
)
def test_estados_sin_enlace(client, setup, auth_headers, status, expected) -> None:
    setup.deployment(status)
    vm = student_vm(client, setup, auth_headers)
    assert (vm["status"], vm["access_url"]) == (expected, None)


def test_lista_pero_aun_sin_acceso(client, setup, auth_headers) -> None:
    setup.deployment(S.READY)
    vm = student_vm(client, setup, auth_headers)
    assert vm["status"] == "waiting" and vm["access_url"] is None and vm["access_from"]


def test_con_el_acceso_abierto_el_alumno_tiene_el_enlace(client, setup, auth_headers) -> None:
    setup.deployment(S.READY, URL)
    assert student_vm(client, setup, auth_headers) == {"status": "ready", "access_url": URL, "access_from": None}


def test_el_profesorado_del_centro_tambien_lo_tiene(client, setup, auth_headers) -> None:
    setup.deployment(S.READY, URL)
    assert teacher_vm(client, setup, auth_headers)["access_url"] == URL


def test_otro_alumno_no_lo_ve(client, setup, auth_headers, make_user) -> None:
    setup.deployment(S.READY, URL)
    other = make_user(email="otro@vma.eus", training_center_id=setup.center.id)
    assert URL not in client.get("/reservations/me", headers=auth_headers(other)).text


def test_el_profesorado_de_otro_centro_no_lo_ve(client, setup, auth_headers, make_user, make_center) -> None:
    setup.deployment(S.READY, URL)
    outsider = make_user(email="fuera@otro.eus", role=Role.TEACHER, training_center_id=make_center(code="OTR").id)
    assert URL not in client.get("/reservations/teacher", headers=auth_headers(outsider)).text


def test_una_reserva_cancelada_no_muestra_el_enlace(client, setup, auth_headers, db_session) -> None:
    setup.deployment(S.READY, URL)  # el worker aún no ha cortado el acceso
    setup.reservation.status = ReservationStatus.CANCELLED
    db_session.commit()
    vm = student_vm(client, setup, auth_headers)
    assert vm["status"] == "ended" and vm["access_url"] is None
