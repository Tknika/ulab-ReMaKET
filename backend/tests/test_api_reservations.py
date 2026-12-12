"""Tests de integración de reservas y maquetas (Fase 2).

Verifican que el refactor de `queries`/`notifications`/`_sync_children`
mantiene el comportamiento observable de la API.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Reservation
from app.models.enums import ReservationStatus, Role


def _mockup_payload(name: str = "Maqueta Demo") -> dict:
    return {
        "translations": [
            {
                "language": "ES",
                "name": name,
                "short_description": "Corta",
                "description": "Larga",
            }
        ],
        "isard_template_id": None,
        "is_published": True,
        "images": [{"url": "https://img.local/a.png", "alt_text": None, "position": 0}],
        "materials": [
            {
                "translations": [
                    {
                        "language": "ES",
                        "title": "Material",
                        "description": None,
                        "type": "URL",
                        "url": "https://mat.local",
                    }
                ]
            }
        ],
        "practices": [
            {
                "translations": [
                    {
                        "language": "ES",
                        "title": "Práctica",
                        "description": "Desc",
                        "pdf_url": "https://pdf.local/p",
                    }
                ]
            }
        ],
        "examples": [],
        "teaching_resources": [
            {
                "translations": [
                    {
                        "language": "ES",
                        "title": "Recurso",
                        "description": "Desc",
                        "pdf_url": "https://pdf.local/r",
                    }
                ]
            }
        ],
    }


class TestMockupCrud:
    def test_profesor_crea_maqueta_con_hijos(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        response = client.post(
            "/mockups/manage",
            headers=auth_headers(teacher),
            json=_mockup_payload(),
        )
        assert response.status_code == 201
        body = response.json()
        assert body["slug"] == "maqueta-demo"
        assert len(body["images"]) == 1
        assert len(body["materials"]) == 1
        assert len(body["practices"]) == 1
        assert len(body["teaching_resources"]) == 1

    def test_actualizar_maqueta_reemplaza_los_hijos(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        created = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        ).json()

        payload = _mockup_payload("Maqueta Editada")
        payload["materials"] = []
        payload["images"] = []
        payload["practices"] = []
        response = client.patch(
            f"/mockups/manage/{created['id']}",
            headers=auth_headers(teacher),
            json=payload,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["translations"][0]["name"] == "Maqueta Editada"
        # Las colecciones enviadas vacías se limpian por completo
        assert body["materials"] == []
        assert body["images"] == []
        assert body["practices"] == []
        # Las colecciones enviadas con datos se conservan
        assert len(body["teaching_resources"]) == 1

    def test_profesor_no_accede_a_maqueta_de_otro_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        c1 = make_center(name="Uno", code="UNO")
        c2 = make_center(name="Dos", code="DOS")
        owner = make_user(
            email="owner@remaket.local", role=Role.TEACHER, training_center_id=c2.id
        )
        intruder = make_user(
            email="intruso@remaket.local", role=Role.TEACHER, training_center_id=c1.id
        )
        created = client.post(
            "/mockups/manage", headers=auth_headers(owner), json=_mockup_payload()
        ).json()

        response = client.get(
            f"/mockups/manage/{created['id']}", headers=auth_headers(intruder)
        )
        assert response.status_code == 403

    def test_maqueta_inexistente_devuelve_404(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        response = client.get(
            "/mockups/manage/no-existe", headers=auth_headers(teacher)
        )
        assert response.status_code == 404

    def test_listado_publico_incluye_imagen_y_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(name="Centro Público", code="PUB")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        )
        response = client.get("/mockups/public")
        assert response.status_code == 200
        items = response.json()
        assert len(items) == 1
        assert items[0]["training_center_name"] == "Centro Público"
        assert items[0]["image_url"] == "https://img.local/a.png"


class TestReservationFlow:
    def _setup(self, client, make_center, make_user, auth_headers, capacity=1):
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=center.id
        )
        mockup = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        ).json()
        starts = datetime.now(timezone.utc) + timedelta(days=2)
        slot = client.post(
            f"/mockups/manage/{mockup['id']}/slots",
            headers=auth_headers(teacher),
            json={
                "starts_at": starts.isoformat(),
                "ends_at": (starts + timedelta(hours=1)).isoformat(),
                "capacity": capacity,
            },
        ).json()
        return center, teacher, student, mockup, slot

    def test_alumno_reserva_un_hueco(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        response = client.post(
            "/reservations",
            headers=auth_headers(student),
            json={"slot_id": slot["id"]},
        )
        assert response.status_code == 201
        assert response.json()["status"] == "CONFIRMED"

    def test_no_se_puede_reservar_dos_veces_el_mismo_hueco(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 409

    def test_hueco_completo_devuelve_409(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers, capacity=1
        )
        other = make_user(
            email="otro@remaket.local", role=Role.STUDENT, training_center_id=None
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.post(
            "/reservations", headers=auth_headers(other), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 409

    def test_alumno_cancela_su_reserva(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        response = client.delete(
            f"/reservations/{created['id']}", headers=auth_headers(student)
        )
        assert response.status_code == 204

    def test_cancelar_dos_veces_devuelve_409(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        client.delete(f"/reservations/{created['id']}", headers=auth_headers(student))
        response = client.delete(
            f"/reservations/{created['id']}", headers=auth_headers(student)
        )
        assert response.status_code == 409

    def test_profesor_ve_las_reservas_de_su_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.get("/reservations/teacher", headers=auth_headers(teacher))
        assert response.status_code == 200
        items = response.json()
        assert len(items) == 1
        assert items[0]["student"]["email"] == "alumno@remaket.local"

    def test_profesor_cancela_reserva_de_su_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        response = client.patch(
            f"/reservations/{created['id']}/teacher-cancel",
            headers=auth_headers(teacher),
            json={"reason": "Motivo"},
        )
        assert response.status_code == 204

    def _reservations_of(self, db_session: Session, slot: dict, student) -> list[Reservation]:
        db_session.expire_all()
        return (
            db_session.query(Reservation)
            .filter(Reservation.slot_id == slot["id"], Reservation.student_id == student.id)
            .order_by(Reservation.created_at)
            .all()
        )

    def test_alumno_vuelve_a_reservar_tras_anular(
        self, client: TestClient, db_session: Session, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        client.delete(f"/reservations/{created['id']}", headers=auth_headers(student))

        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )

        assert response.status_code == 201
        assert response.json()["id"] != created["id"]
        assert response.json()["status"] == "CONFIRMED"
        # La anulada se queda como historial.
        statuses = {r.id: r.status for r in self._reservations_of(db_session, slot, student)}
        assert statuses == {
            created["id"]: ReservationStatus.CANCELLED,
            response.json()["id"]: ReservationStatus.CONFIRMED,
        }

    def test_alumno_vuelve_a_reservar_tras_anulacion_del_profesor(
        self, client: TestClient, db_session: Session, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        client.patch(
            f"/reservations/{created['id']}/teacher-cancel",
            headers=auth_headers(teacher),
            json={"reason": "Motivo"},
        )

        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )

        assert response.status_code == 201
        cancelled = self._reservations_of(db_session, slot, student)[0]
        assert cancelled.status == ReservationStatus.CANCELLED
        assert cancelled.cancellation_reason == "Motivo"

    def test_tras_volver_a_reservar_no_se_reserva_otra_vez(
        self, client: TestClient, db_session: Session, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        client.delete(f"/reservations/{created['id']}", headers=auth_headers(student))
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )

        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )

        assert response.status_code == 409
        assert len(self._reservations_of(db_session, slot, student)) == 2

    def test_la_base_de_datos_impide_dos_reservas_vivas_en_la_franja(
        self, client: TestClient, db_session: Session, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, mockup, slot = self._setup(
            client, make_center, make_user, auth_headers, capacity=5
        )

        def _add(status: ReservationStatus) -> None:
            db_session.add(
                Reservation(
                    mockup_id=mockup["id"],
                    slot_id=slot["id"],
                    student_id=student.id,
                    status=status,
                )
            )
            db_session.flush()

        _add(ReservationStatus.CANCELLED)
        _add(ReservationStatus.CANCELLED)
        _add(ReservationStatus.CONFIRMED)
        with pytest.raises(IntegrityError, match="uq_slot_student_active"):
            with db_session.begin_nested():
                _add(ReservationStatus.CONFIRMED)

    def test_profesor_de_otro_centro_no_cancela(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        other_center = make_center(name="Otro", code="OTRO")
        intruder = make_user(
            email="intruso@remaket.local",
            role=Role.TEACHER,
            training_center_id=other_center.id,
        )
        response = client.patch(
            f"/reservations/{created['id']}/teacher-cancel",
            headers=auth_headers(intruder),
            json={"reason": "Motivo"},
        )
        assert response.status_code == 403

    def test_cancelacion_masiva_de_reservas(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        created = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        ).json()
        response = client.patch(
            "/reservations/teacher/bulk-cancel",
            headers=auth_headers(teacher),
            json={"reservation_ids": [created["id"]], "reason": "Motivo"},
        )
        assert response.status_code == 204

    def test_cancelar_hueco_cancela_sus_reservas(
        self, client: TestClient, make_center, make_user, auth_headers, db_session: Session
    ) -> None:
        _, teacher, student, mockup, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.patch(
            f"/mockups/manage/{mockup['id']}/slots/{slot['id']}/cancel",
            headers=auth_headers(teacher),
            json={"reason": "Cancelado"},
        )
        assert response.status_code == 200

        db_session.expire_all()
        reservation = db_session.query(Reservation).one()
        assert reservation.status == ReservationStatus.CANCELLED
        assert reservation.cancellation_reason == "Cancelado"

    def test_contador_de_reservas_en_detalle_publico(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, student, mockup, slot = self._setup(
            client, make_center, make_user, auth_headers, capacity=3
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.get(f"/mockups/public/{mockup['slug']}")
        assert response.status_code == 200
        slots = response.json()["availability_slots"]
        assert slots[0]["reservations_count"] == 1
        assert slots[0]["capacity"] == 3

    def test_no_se_puede_borrar_maqueta_con_reservas(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, mockup, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.delete(
            f"/mockups/manage/{mockup['id']}", headers=auth_headers(teacher)
        )
        assert response.status_code == 409

    def test_no_se_puede_borrar_alumno_con_reservas(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, teacher, student, _, slot = self._setup(
            client, make_center, make_user, auth_headers
        )
        client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        response = client.delete(
            f"/users/students/{student.id}", headers=auth_headers(teacher)
        )
        assert response.status_code == 409


class TestSlotAllowedCenters:
    """Restricción de reserva a centros concretos por franja."""

    def _setup(self, client, make_center, make_user, auth_headers, allowed_center_ids):
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        mockup = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        ).json()
        starts = datetime.now(timezone.utc) + timedelta(days=2)
        slot = client.post(
            f"/mockups/manage/{mockup['id']}/slots",
            headers=auth_headers(teacher),
            json={
                "starts_at": starts.isoformat(),
                "ends_at": (starts + timedelta(hours=1)).isoformat(),
                "capacity": 5,
                "allowed_center_ids": allowed_center_ids,
            },
        ).json()
        return center, teacher, mockup, slot

    def test_crear_hueco_con_centros_permitidos(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        allowed = make_center(name="Permitido", code="PERM")
        _, _, _, slot = self._setup(
            client, make_center, make_user, auth_headers, [allowed.id]
        )
        assert slot["allowed_centers"] == [{"id": allowed.id, "name": "Permitido"}]

    def test_crear_hueco_sin_centros_queda_abierto(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, _, slot = self._setup(client, make_center, make_user, auth_headers, [])
        assert slot["allowed_centers"] == []

    def test_centro_inexistente_devuelve_404(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        mockup = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        ).json()
        starts = datetime.now(timezone.utc) + timedelta(days=2)
        response = client.post(
            f"/mockups/manage/{mockup['id']}/slots",
            headers=auth_headers(teacher),
            json={
                "starts_at": starts.isoformat(),
                "ends_at": (starts + timedelta(hours=1)).isoformat(),
                "allowed_center_ids": ["no-existe"],
            },
        )
        assert response.status_code == 404

    def test_alumno_de_centro_permitido_reserva(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        allowed = make_center(name="Permitido", code="PERM")
        _, _, _, slot = self._setup(
            client, make_center, make_user, auth_headers, [allowed.id]
        )
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=allowed.id
        )
        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 201

    def test_alumno_de_otro_centro_no_reserva(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        allowed = make_center(name="Permitido", code="PERM")
        other = make_center(name="Otro", code="OTRO")
        _, _, _, slot = self._setup(
            client, make_center, make_user, auth_headers, [allowed.id]
        )
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=other.id
        )
        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 403

    def test_alumno_sin_centro_no_reserva_hueco_restringido(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        allowed = make_center(name="Permitido", code="PERM")
        _, _, _, slot = self._setup(
            client, make_center, make_user, auth_headers, [allowed.id]
        )
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=None
        )
        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 403

    def test_hueco_abierto_permite_cualquier_centro(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        _, _, _, slot = self._setup(client, make_center, make_user, auth_headers, [])
        student = make_user(
            email="alumno@remaket.local", role=Role.STUDENT, training_center_id=None
        )
        response = client.post(
            "/reservations", headers=auth_headers(student), json={"slot_id": slot["id"]}
        )
        assert response.status_code == 201

    def test_detalle_publico_expone_centros_permitidos(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        allowed = make_center(name="Permitido", code="PERM")
        _, _, mockup, _ = self._setup(
            client, make_center, make_user, auth_headers, [allowed.id]
        )
        response = client.get(f"/mockups/public/{mockup['slug']}")
        assert response.status_code == 200
        slots = response.json()["availability_slots"]
        assert slots[0]["allowed_centers"] == [{"id": allowed.id, "name": "Permitido"}]

    def test_batch_crea_huecos_con_centros_permitidos(
        self, client: TestClient, make_center, make_user, auth_headers
    ) -> None:
        center = make_center(code="C1")
        allowed = make_center(name="Permitido", code="PERM")
        teacher = make_user(
            email="profe@remaket.local", role=Role.TEACHER, training_center_id=center.id
        )
        mockup = client.post(
            "/mockups/manage", headers=auth_headers(teacher), json=_mockup_payload()
        ).json()
        response = client.post(
            f"/mockups/manage/{mockup['id']}/slots/batch",
            headers=auth_headers(teacher),
            json={
                "start_date": "2026-10-05",
                "end_date": "2026-10-06",
                "weekdays": [0, 1, 2, 3, 4],
                "ranges": [{"start_time": "09:00", "end_time": "10:00"}],
                "capacity": 2,
                "allowed_center_ids": [allowed.id],
            },
        )
        assert response.status_code == 201
        slots = response.json()
        assert len(slots) == 2
        assert all(
            s["allowed_centers"] == [{"id": allowed.id, "name": "Permitido"}]
            for s in slots
        )
