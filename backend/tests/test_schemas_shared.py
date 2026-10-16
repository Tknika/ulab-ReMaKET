"""Tests de los schemas compartidos de Fase 5.

Cubren `CancellationRequest`, `PageParams` y la unificación de schemas
(slots, recursos docentes y centros de formación).
"""

import pytest
from pydantic import ValidationError

from app.schemas.availability_slot import (
    BulkCancelSlotsRequest,
    CancelSlotRequest,
)
from app.schemas.base import MAX_PAGE_SIZE, CancellationRequest, PageParams
from app.schemas.mockup import (
    DocumentInput,
    DocumentItemResponse,
    ManagedAvailabilitySlotResponse,
    PublicAvailabilitySlotResponse,
    TeacherResourceInput,
    TeacherResourceResponse,
)
from app.schemas.reservation import (
    BulkCancelReservationsRequest,
    CancelReservationByTeacherRequest,
)
from app.schemas.training_center import (
    CreateTrainingCenterRequest,
    UpdateTrainingCenterRequest,
)


class TestCancellationRequest:
    def test_acepta_un_motivo(self) -> None:
        assert CancellationRequest(reason="Ya no puedo").reason == "Ya no puedo"

    def test_rechaza_campos_extra(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest(reason="x", otro="y")

    def test_requiere_el_motivo(self) -> None:
        with pytest.raises(ValidationError):
            CancellationRequest()  # type: ignore[call-arg]


class TestCancellationSchemasReutilizanLaBase:
    @pytest.mark.parametrize(
        "schema",
        [
            CancelSlotRequest,
            BulkCancelSlotsRequest,
            CancelReservationByTeacherRequest,
            BulkCancelReservationsRequest,
        ],
    )
    def test_derivan_de_cancellation_request(self, schema) -> None:
        assert issubclass(schema, CancellationRequest)

    def test_cancel_slot_solo_necesita_motivo(self) -> None:
        dto = CancelSlotRequest(reason="Cancelado")
        assert dto.reason == "Cancelado"

    def test_bulk_cancel_slots_conserva_slot_ids(self) -> None:
        dto = BulkCancelSlotsRequest(slot_ids=["a", "b"], reason="x")
        assert dto.slot_ids == ["a", "b"]
        assert dto.reason == "x"

    def test_bulk_cancel_reservations_conserva_reservation_ids(self) -> None:
        dto = BulkCancelReservationsRequest(reservation_ids=["r1"], reason="y")
        assert dto.reservation_ids == ["r1"]

    def test_los_bulk_siguen_rechazando_campos_extra(self) -> None:
        with pytest.raises(ValidationError):
            BulkCancelSlotsRequest(slot_ids=[], reason="x", extra=1)


class TestPageParams:
    def test_por_defecto_no_pagina(self) -> None:
        params = PageParams()
        assert params.limit is None
        assert params.offset == 0
        assert params.is_active is False

    def test_sin_limite_devuelve_todo(self) -> None:
        items = list(range(10))
        assert PageParams().apply(items) == items

    def test_aplica_limite(self) -> None:
        assert PageParams(limit=3).apply(list(range(10))) == [0, 1, 2]

    def test_aplica_offset(self) -> None:
        assert PageParams(offset=7).apply(list(range(10))) == [7, 8, 9]

    def test_aplica_limite_y_offset(self) -> None:
        assert PageParams(limit=2, offset=3).apply(list(range(10))) == [3, 4]

    def test_offset_mas_alla_del_final_devuelve_vacio(self) -> None:
        assert PageParams(offset=99).apply(list(range(5))) == []

    def test_limite_mayor_que_la_lista_devuelve_todo(self) -> None:
        assert PageParams(limit=100).apply([1, 2]) == [1, 2]

    def test_is_active_con_limite(self) -> None:
        assert PageParams(limit=10).is_active is True

    def test_is_active_con_offset(self) -> None:
        assert PageParams(offset=1).is_active is True

    def test_el_limite_maximo_esta_definido(self) -> None:
        assert MAX_PAGE_SIZE > 0


class TestAvailabilitySlotSchemas:
    def test_managed_hereda_de_public(self) -> None:
        assert issubclass(ManagedAvailabilitySlotResponse, PublicAvailabilitySlotResponse)

    def test_managed_anade_recurrencia_y_motivo(self) -> None:
        fields = ManagedAvailabilitySlotResponse.model_fields
        assert "recurrence_group" in fields
        assert "cancellation_reason" in fields

    def test_managed_conserva_los_campos_publicos(self) -> None:
        public_fields = set(PublicAvailabilitySlotResponse.model_fields)
        managed_fields = set(ManagedAvailabilitySlotResponse.model_fields)
        assert public_fields.issubset(managed_fields)


class TestTeacherResourceSchemas:
    def test_response_es_alias_de_document_item(self) -> None:
        assert TeacherResourceResponse is DocumentItemResponse

    def test_input_es_alias_de_document_input(self) -> None:
        assert TeacherResourceInput is DocumentInput


class TestTrainingCenterSchemas:
    def test_update_hereda_de_create(self) -> None:
        assert issubclass(UpdateTrainingCenterRequest, CreateTrainingCenterRequest)

    def test_comparten_exactamente_los_mismos_campos(self) -> None:
        assert (
            set(UpdateTrainingCenterRequest.model_fields)
            == set(CreateTrainingCenterRequest.model_fields)
        )

    def test_create_acepta_los_campos_opcionales(self) -> None:
        dto = CreateTrainingCenterRequest(name="Centro", code="C1")
        assert dto.description is None
        assert dto.logo_url is None

    def test_update_rechaza_campos_extra(self) -> None:
        with pytest.raises(ValidationError):
            UpdateTrainingCenterRequest(name="C", code="C1", extra=1)
