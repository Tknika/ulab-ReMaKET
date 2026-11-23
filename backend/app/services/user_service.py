import csv
import hashlib
import io
import re
import secrets
import unicodedata
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.mappers import user_to_auth, user_to_managed
from app.models import Mockup, Reservation, User
from app.models.enums import Language, Role
from app.policies import ensure_email_available, ensure_same_center, find_user_by_email
from app.schemas.auth import AuthUserResponse
from app.schemas.user import (
    ChangePasswordRequest,
    ChangeUserPasswordRequest,
    CreateManagedUserRequest,
    ImportStudentsCsvRequest,
    ImportStudentsCsvResult,
    ManagedUserAdminRequest,
    ManagedUserResponse,
    UpdateManagedUserRequest,
    UpdateProfileRequest,
)
from app.services import linked_accounts
from app.services.auth_service import hash_password, verify_password


def _normalize_csv_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.lstrip("\ufeff").strip().lower())
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")


def _get_csv_value(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return ""


def _build_csv_reader(csv_content: str) -> csv.DictReader:
    normalized_content = csv_content.lstrip("\ufeff")
    sample = normalized_content[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(normalized_content), dialect=dialect)
    if reader.fieldnames is not None:
        reader.fieldnames = [_normalize_csv_key(field or "") for field in reader.fieldnames]
    return reader


def _to_managed_response(user: User) -> ManagedUserResponse:
    return user_to_managed(user)


def get_me(user: User) -> AuthUserResponse:
    return user_to_auth(user)


def update_profile(db: Session, user: User, dto: UpdateProfileRequest) -> AuthUserResponse:
    user.first_name = dto.first_name
    user.last_name = dto.last_name
    user.locale = dto.locale
    db.commit()
    db.refresh(user)
    return get_me(user)


def change_password(db: Session, user: User, dto: ChangePasswordRequest) -> None:
    if not verify_password(dto.current_password, user.password_hash):
        raise ValidationError("Contraseña actual incorrecta")
    user.password_hash = hash_password(dto.new_password)
    user.must_change_password = False
    db.commit()
    linked_accounts.queue_password(db, user, dto.new_password)


def force_change_password(db: Session, user: User, new_password: str) -> None:
    """Cambia la contraseña sin requerir la actual. Solo válido si must_change_password=True."""
    if not user.must_change_password:
        raise ForbiddenError("No se puede usar este endpoint sin cambio forzado activo")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    db.commit()
    linked_accounts.queue_password(db, user, new_password)


def list_users_by_role(db: Session, role: Role) -> list[ManagedUserResponse]:
    users = db.query(User).filter(User.role == role).all()
    return [_to_managed_response(u) for u in users]


def list_all_managed_users(db: Session) -> list[ManagedUserResponse]:
    users = db.query(User).all()
    return [_to_managed_response(u) for u in users]


def create_managed_user(
    db: Session, dto: ManagedUserAdminRequest
) -> ManagedUserResponse:
    ensure_email_available(db, dto.email)
    user = User(
        id=str(uuid4()),
        first_name=dto.first_name,
        last_name=dto.last_name,
        email=dto.email.lower(),
        password_hash=hash_password(dto.password),
        role=dto.role,
        locale=dto.locale,
        training_center_id=dto.training_center_id,
        is_active=dto.is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    linked_accounts.queue_password(db, user, dto.password)
    return _to_managed_response(user)


def update_managed_user(
    db: Session, user_id: str, dto: UpdateManagedUserRequest
) -> ManagedUserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Usuario no encontrado")
    # Check email uniqueness if changed
    if user.email != dto.email.lower():
        ensure_email_available(db, dto.email, exclude_user_id=user.id)
    user.first_name = dto.first_name
    user.last_name = dto.last_name
    user.email = dto.email.lower()
    user.role = dto.role
    user.locale = dto.locale
    user.training_center_id = dto.training_center_id
    user.is_active = dto.is_active
    db.commit()
    db.refresh(user)
    return _to_managed_response(user)


def change_user_password(
    db: Session, user_id: str, dto: ChangeUserPasswordRequest
) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Usuario no encontrado")
    user.password_hash = hash_password(dto.new_password)
    user.must_change_password = dto.force_change_password
    db.commit()
    linked_accounts.queue_password(db, user, dto.new_password)


def delete_user(db: Session, user_id: str) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Usuario no encontrado")
    has_reservations = (
        db.query(Reservation).filter(Reservation.student_id == user_id).first() is not None
    )
    has_mockups = (
        db.query(Mockup).filter(Mockup.created_by_id == user_id).first() is not None
    )
    if has_reservations or has_mockups:
        raise ConflictError(
            "No se puede eliminar el usuario: tiene reservas o maquetas asociadas"
        )
    db.delete(user)
    db.commit()


def create_student(
    db: Session, dto: CreateManagedUserRequest, teacher: User
) -> ManagedUserResponse:
    ensure_email_available(db, dto.email)
    student = User(
        id=str(uuid4()),
        first_name=dto.first_name,
        last_name=dto.last_name,
        email=dto.email.lower(),
        password_hash=hash_password(dto.password),
        role=Role.STUDENT,
        locale=dto.locale,
        training_center_id=teacher.training_center_id,
        is_active=True,
        must_change_password=True,
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return _to_managed_response(student)


def list_students_for_teacher(db: Session, teacher: User) -> list[ManagedUserResponse]:
    students = (
        db.query(User)
        .filter(
            User.role == Role.STUDENT,
            User.training_center_id == teacher.training_center_id,
        )
        .all()
    )
    return [_to_managed_response(u) for u in students]


def update_student(
    db: Session, user_id: str, dto: UpdateManagedUserRequest, teacher: User
) -> ManagedUserResponse:
    student = db.get(User, user_id)
    if student is None or student.role != Role.STUDENT:
        raise NotFoundError("Alumno no encontrado")
    ensure_same_center(teacher, student)
    if student.email != dto.email.lower():
        ensure_email_available(db, dto.email, exclude_user_id=student.id)
    student.first_name = dto.first_name
    student.last_name = dto.last_name
    student.email = dto.email.lower()
    student.locale = dto.locale
    student.is_active = dto.is_active
    db.commit()
    db.refresh(student)
    return _to_managed_response(student)


def delete_student(db: Session, user_id: str, teacher: User) -> None:
    student = db.get(User, user_id)
    if student is None or student.role != Role.STUDENT:
        raise NotFoundError("Alumno no encontrado")
    ensure_same_center(teacher, student)
    has_reservations = (
        db.query(Reservation).filter(Reservation.student_id == user_id).first() is not None
    )
    if has_reservations:
        raise ConflictError(
            "No se puede eliminar el alumno: tiene reservas asociadas"
        )
    db.delete(student)
    db.commit()


def change_student_password(
    db: Session, user_id: str, dto: ChangeUserPasswordRequest, teacher: User
) -> None:
    """Cambia la contraseña de un alumno del centro del profesor."""
    student = db.get(User, user_id)
    if student is None or student.role != Role.STUDENT:
        raise NotFoundError("Alumno no encontrado")
    ensure_same_center(teacher, student)
    change_user_password(db, user_id, dto)


def import_students_csv(
    db: Session, dto: ImportStudentsCsvRequest, teacher: User
) -> ImportStudentsCsvResult:
    reader = _build_csv_reader(dto.csv_content)
    created: list[ManagedUserResponse] = []
    skipped: list[str] = []

    for row in reader:
        email = _get_csv_value(row, "email", "correo", "correo_electronico", "mail").lower()
        first_name = _get_csv_value(row, "first_name", "nombre", "nombres", "name")
        last_name = _get_csv_value(row, "last_name", "apellido", "apellidos", "surname")
        password = _get_csv_value(row, "password", "contrasena", "clave") or "Remaket123!"

        if not email or not first_name:
            skipped.append(email or "(vacío)")
            continue

        existing = find_user_by_email(db, email)
        if existing:
            skipped.append(email)
            continue

        locale_str = (_get_csv_value(row, "locale", "idioma", "language") or dto.default_locale.value).upper()
        try:
            locale = Language(locale_str)
        except ValueError:
            locale = dto.default_locale

        student = User(
            id=str(uuid4()),
            first_name=first_name,
            last_name=last_name,
            email=email,
            password_hash=hash_password(password),
            role=Role.STUDENT,
            locale=locale,
            training_center_id=teacher.training_center_id,
            is_active=True,
            must_change_password=True,
        )
        db.add(student)
        db.flush()
        created.append(_to_managed_response(student))

    db.commit()
    return ImportStudentsCsvResult(
        created_count=len(created),
        skipped_count=len(skipped),
        created_users=created,
        skipped_emails=skipped,
    )


# ─── Password reset ───────────────────────────────────────────────────────────

_RESET_TOKEN_TTL_HOURS = 1


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def _as_utc(value: datetime) -> datetime:
    """Normaliza un datetime a UTC con zona.

    Algunos backends (p. ej. SQLite) devuelven datetimes sin zona aunque la
    columna sea `timezone=True`; sin esto la comparación con `now(utc)`
    fallaría con TypeError.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def create_password_reset_token(db: Session, email: str) -> str | None:
    """Genera un token de reset, lo guarda en BD y devuelve el token en claro.
    Devuelve None si el email no existe (no revelamos si existe o no)."""
    user = find_user_by_email(db, email)
    if user is None or not user.is_active:
        return None
    raw_token = secrets.token_urlsafe(32)
    user.password_reset_token_hash = _hash_token(raw_token)
    user.password_reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=_RESET_TOKEN_TTL_HOURS)
    db.commit()
    return raw_token


def reset_password_with_token(db: Session, raw_token: str, new_password: str) -> None:
    token_hash = _hash_token(raw_token)
    user = db.query(User).filter(User.password_reset_token_hash == token_hash).first()
    if user is None:
        raise ValidationError("Token inválido o caducado")
    if user.password_reset_token_expires_at is None or \
            _as_utc(user.password_reset_token_expires_at) < datetime.now(timezone.utc):
        raise ValidationError("Token inválido o caducado")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.password_reset_token_hash = None
    user.password_reset_token_expires_at = None
    db.commit()
    linked_accounts.queue_password(db, user, new_password)

