"""Tests de los validadores compartidos en `app.schemas.base` (Fase 1)."""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel, ValidationError

from app.schemas.base import (
    MIN_SLOT_DURATION,
    LooseEmail,
    StrongPassword,
    validate_email,
    validate_password,
)


class _EmailModel(BaseModel):
    email: LooseEmail


class _PasswordModel(BaseModel):
    password: StrongPassword


class TestValidateEmail:
    def test_normaliza_a_minusculas_y_quita_espacios(self) -> None:
        assert validate_email("  User@Example.COM  ") == "user@example.com"

    @pytest.mark.parametrize(
        "value", ["sin-arroba", "a@b", "a b@c.com", "@example.com", ""]
    )
    def test_rechaza_formatos_invalidos(self, value: str) -> None:
        with pytest.raises(ValueError):
            validate_email(value)

    def test_se_usa_como_tipo_anotado_en_los_schemas(self) -> None:
        model = _EmailModel(email="Mixed@Case.IO")
        assert model.email == "mixed@case.io"

    def test_el_schema_rechaza_email_invalido(self) -> None:
        with pytest.raises(ValidationError):
            _EmailModel(email="no-es-un-email")


class TestValidatePassword:
    @pytest.mark.parametrize(
        "value", ["Abcdef1!", "Zz9$zzzz", "My-Str0ng.Pwd"]
    )
    def test_acepta_passwords_validas(self, value: str) -> None:
        assert validate_password(value) == value

    @pytest.mark.parametrize(
        "value",
        [
            "short1!",        # menos de 8
            "alllowercase1!", # sin mayúscula
            "ALLUPPERCASE1!", # sin minúscula
            "NoNumber!!",     # sin dígito
            "NoSpecial1",     # sin carácter especial
        ],
    )
    def test_rechaza_passwords_debiles(self, value: str) -> None:
        with pytest.raises(ValueError):
            validate_password(value)

    def test_el_schema_rechaza_password_debil(self) -> None:
        with pytest.raises(ValidationError):
            _PasswordModel(password="debil")


class TestValidateSlotWindow:
    def test_acepta_ventana_de_exactamente_30_minutos(self) -> None:
        from app.schemas.base import validate_slot_window

        start = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)
        validate_slot_window(start, start + MIN_SLOT_DURATION)

    def test_rechaza_fin_anterior_o_igual_al_inicio(self) -> None:
        from app.schemas.base import validate_slot_window

        start = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError):
            validate_slot_window(start, start)

    def test_rechaza_ventanas_demasiado_cortas(self) -> None:
        from app.schemas.base import validate_slot_window

        start = datetime(2030, 1, 1, 9, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError):
            validate_slot_window(start, start + timedelta(minutes=10))
