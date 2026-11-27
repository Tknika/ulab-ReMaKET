"""Tests del límite de máquinas simultáneas de IsardVDI al reservar."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.integrations.isard import IsardSettings
from app.models import AvailabilitySlot, Reservation
from app.models.enums import ReservationStatus, Role
from app.services import vm_capacity

DAY = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=2)


def at(hour: float) -> datetime:
    return DAY + timedelta(hours=hour)


@pytest.fixture()
def limit(monkeypatch: pytest.MonkeyPatch):
    def _set(value: int) -> None:
        settings = IsardSettings(max_concurrent_vms=value, lead_minutes=15, grace_minutes=15)
        monkeypatch.setattr(vm_capacity, "get_isard_settings", lambda: settings)

    _set(2)
    return _set


class Campus:
    def __init__(self, db, make_center, make_user, make_slot) -> None:
        self.db = db
        self.make_slot = make_slot
        self.center = make_center(code="CAP")
        self.teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=self.center.id
        )
        self.student = make_user(email="nuevo@remaket.local", training_center_id=self.center.id)
        self._n = 0

    def slot(self, start: float, end: float, *, template: bool = True) -> AvailabilitySlot:
        mockup, slot = self.make_slot(
            training_center_id=self.center.id,
            created_by_id=self.teacher.id,
            starts_at=at(start),
            ends_at=at(end),
        )
        mockup.isard_template_id = "tpl" if template else None
        self.db.commit()
        return slot

    def booked(self, start: float, end: float, **kwargs) -> AvailabilitySlot:
        """Una franja con una reserva de otro alumno."""
        slot = self.slot(start, end, **kwargs)
        self._n += 1
        self.db.add(
            Reservation(
                id=str(uuid4()),
                mockup_id=slot.mockup_id,
                slot_id=slot.id,
                student_id=self._other(),
                status=ReservationStatus.CONFIRMED,
            )
        )
        self.db.commit()
        return slot

    def _other(self) -> str:
        from app.models import User

        user = User(
            id=str(uuid4()),
            first_name="Otro",
            last_name=str(self._n),
            email=f"otro{self._n}@remaket.local",
            password_hash="x",
            role=Role.STUDENT,
            training_center_id=self.center.id,
        )
        self.db.add(user)
        self.db.flush()
        return user.id


@pytest.fixture()
def campus(db_session, make_center, make_user, make_slot) -> Campus:
    return Campus(db_session, make_center, make_user, make_slot)


def reserve(client: TestClient, auth_headers, campus: Campus, slot: AvailabilitySlot):
    return client.post(
        "/reservations", headers=auth_headers(campus.student), json={"slot_id": slot.id}
    )


class TestVmCapacity:
    def test_admite_hasta_el_limite(self, client, auth_headers, campus, limit) -> None:
        campus.booked(10, 11)
        assert reserve(client, auth_headers, campus, campus.slot(10, 11)).status_code == 201

    def test_rechaza_si_se_supera_el_limite(self, client, auth_headers, campus, limit) -> None:
        campus.booked(10, 11)
        campus.booked(10.5, 11.5)
        response = reserve(client, auth_headers, campus, campus.slot(10, 11))
        assert response.status_code == 409
        assert "máquinas virtuales" in response.json()["detail"]

    def test_cuenta_el_pico_real_no_todas_las_que_se_cruzan(
        self, client, auth_headers, campus, limit
    ) -> None:
        # Ambas se cruzan con la nueva franja, pero nunca a la vez entre sí.
        campus.booked(8, 9.5)
        campus.booked(11.5, 13)
        assert reserve(client, auth_headers, campus, campus.slot(9, 12)).status_code == 201

    def test_los_margenes_cuentan_como_ocupacion(
        self, client, auth_headers, campus, limit
    ) -> None:
        # Terminan a las 10:00 pero sus máquinas siguen vivas el margen de 15 min.
        campus.booked(9, 10)
        campus.booked(9, 10)
        assert reserve(client, auth_headers, campus, campus.slot(10, 11)).status_code == 409

    def test_fuera_de_los_margenes_no_cuenta(self, client, auth_headers, campus, limit) -> None:
        campus.booked(8, 9)
        campus.booked(8, 9)
        assert reserve(client, auth_headers, campus, campus.slot(10, 11)).status_code == 201

    def test_no_cuentan_canceladas_ni_maquetas_sin_plantilla(
        self, client, auth_headers, campus, db_session, limit
    ) -> None:
        campus.booked(10, 11, template=False)
        cancelled = campus.booked(10, 11)
        db_session.query(Reservation).filter_by(slot_id=cancelled.id).update(
            {"status": ReservationStatus.CANCELLED}
        )
        db_session.commit()
        assert reserve(client, auth_headers, campus, campus.slot(10, 11)).status_code == 201

    def test_una_maqueta_sin_plantilla_no_consume_capacidad(
        self, client, auth_headers, campus, limit
    ) -> None:
        campus.booked(10, 11)
        campus.booked(10, 11)
        assert reserve(client, auth_headers, campus, campus.slot(10, 11, template=False)).status_code == 201

    def test_sin_limite_configurado_no_se_comprueba(
        self, client, auth_headers, campus, limit
    ) -> None:
        limit(0)
        for _ in range(3):
            campus.booked(10, 11)
        assert reserve(client, auth_headers, campus, campus.slot(10, 11)).status_code == 201
