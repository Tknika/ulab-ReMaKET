"""Cifrado de contraseñas con bcrypt (``app.services.auth_service``)."""

from app.services.auth_service import hash_password, verify_password

# Hashes generados con passlib 1.7.4 y bcrypt 4.0.1, lo que cifraba las
# contraseñas antes de usar bcrypt directamente: los de la base de datos deben
# seguir validando.
PASSLIB_HASH = "$2b$04$F8oK.SEpVkifRvIs0t9rpeB.ra0xlkuElrc.KAgEphj.nbcJSFYO6"  # ChangeMe123!
LONG_PASSWORD = "Á" * 40 + "x"  # 81 bytes en UTF-8
PASSLIB_LONG_HASH = "$2b$04$Fk.ntKaER8XY2vEIywaY8ulbB40uUtGAyZREHbNlE0B2y9n.i3IlW"


def test_cifra_y_comprueba() -> None:
    hashed = hash_password("ChangeMe123!")
    assert hashed.startswith("$2b$")
    assert verify_password("ChangeMe123!", hashed)
    assert not verify_password("ChangeMe123?", hashed)


def test_valida_los_hashes_de_passlib() -> None:
    assert verify_password("ChangeMe123!", PASSLIB_HASH)
    assert not verify_password("ChangeMe123?", PASSLIB_HASH)


def test_una_contrasena_de_mas_de_72_bytes_se_recorta_como_antes() -> None:
    # bcrypt solo usa los primeros 72 bytes; bcrypt 5 rechaza las más largas
    # en lugar de recortarlas, así que se recortan antes de llamarlo.
    assert verify_password(LONG_PASSWORD, PASSLIB_LONG_HASH)
    assert verify_password("Á" * 36, PASSLIB_LONG_HASH)
    assert not verify_password("Á" * 35, PASSLIB_LONG_HASH)
    assert verify_password(LONG_PASSWORD, hash_password(LONG_PASSWORD))
