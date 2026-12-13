"""Tests de `app.schemas.availability_slot` tras usar el validador compartido."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.availability_slot import (
    BatchAvailabilityRangeInput,
    CreateAvailabilitySlotRequest,
)

_START = datetime(2030, 5, 20, 9, 0, tzinfo=UTC)


class TestCreateAvailabilitySlotRequest:
    def test_acepta_ventana_valida(self) -> None:
        dto = CreateAvailabilitySlotRequest(
            starts_at=_START, ends_at=_START + timedelta(hours=1)
        )
        assert dto.capacity == 1

    def test_rechaza_fin_anterior_al_inicio(self) -> None:
        with pytest.raises(ValidationError):
            CreateAvailabilitySlotRequest(
                starts_at=_START, ends_at=_START - timedelta(hours=1)
            )

    def test_rechaza_duracion_menor_de_30_minutos(self) -> None:
        with pytest.raises(ValidationError):
            CreateAvailabilitySlotRequest(
                starts_at=_START, ends_at=_START + timedelta(minutes=20)
            )


class TestBatchAvailabilityRangeInput:
    def test_acepta_rango_valido(self) -> None:
        from datetime import time

        dto = BatchAvailabilityRangeInput(start_time=time(9, 0), end_time=time(10, 0))
        assert dto.start_time.hour == 9

    def test_rechaza_rango_invertido(self) -> None:
        from datetime import time

        with pytest.raises(ValidationError):
            BatchAvailabilityRangeInput(start_time=time(10, 0), end_time=time(9, 0))

    def test_rechaza_rango_demasiado_corto(self) -> None:
        from datetime import time

        with pytest.raises(ValidationError):
            BatchAvailabilityRangeInput(start_time=time(9, 0), end_time=time(9, 10))
