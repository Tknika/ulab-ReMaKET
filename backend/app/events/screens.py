"""Lo que ven las pantallas: la audiencia de cada evento equivale a los permisos.

Quien puede ver un dato en su pantalla recibe el aviso de que ha cambiado y
vuelve a pedirlo a su endpoint REST. Ver la tabla de eventos de «Actualización
en tiempo real» en ``docs/APLICACION.md``.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.events import ADMINS, EVERYONE, Rule, Snapshot, one, register, teachers, to, user
from app.models import (
    AvailabilitySlot,
    BackupRun,
    Gateway,
    GatewayBackup,
    ImpersonationRequest,
    ImpersonationSession,
    IsardCatalogTemplate,
    LinkedAccount,
    Mockup,
    MockupDevice,
    MockupImage,
    MockupResource,
    MockupTranslation,
    PasswordOutbox,
    Reservation,
    User,
    VmDeployment,
)
from app.models.enums import Role

# ── Audiencias ────────────────────────────────────────────────────────────────


def _users(snaps: list[Snapshot], key: str) -> set[str]:
    return {user(uid) for s in snaps for uid in s.values(key)}


def _center_teachers(session: Session, mockup_ids: Iterable[str]) -> set[str]:
    ids = set(mockup_ids)
    if not ids:
        return set()
    centers = session.scalars(select(Mockup.training_center_id).where(Mockup.id.in_(ids)))
    return {teachers(c) for c in centers if c}


def _reservation_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El alumno de la reserva y el profesorado del centro de la maqueta."""
    return _users(snaps, "student_id") | _center_teachers(
        session, {m for s in snaps for m in s.values("mockup_id")}
    )


def _deployment_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    ids = {r for s in snaps for r in s.values("reservation_id")}
    if not ids:
        return set()
    rows = session.execute(
        select(Reservation.student_id, Reservation.mockup_id).where(Reservation.id.in_(ids))
    ).all()
    return {user(r.student_id) for r in rows} | _center_teachers(session, {r.mockup_id for r in rows})


def _linked_account_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El usuario (su perfil) y la administración (la lista de usuarios)."""
    return {ADMINS} | _users(snaps, "user_id")


def _gateway_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y el profesorado del centro (el de antes y el de ahora)."""
    return {ADMINS} | {teachers(c) for s in snaps for c in s.values("training_center_id")}


def _mockup_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y el profesorado del centro de la maqueta."""
    return {ADMINS} | {teachers(c) for s in snaps for c in s.values("training_center_id")}


def _mockup_parts_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """Lo mismo para las partes de la ficha (textos, imágenes, recursos)."""
    return {ADMINS} | _center_teachers(session, {m for s in snaps for m in s.values("mockup_id")})


def _everyone(session: Session, snaps: list[Snapshot]) -> set[str]:
    return {EVERYONE}


def _user_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración y, si es alumnado, el profesorado de su centro (el de antes y el de ahora)."""
    centers = {c for s in snaps if Role.STUDENT in s.values("role") for c in s.values("training_center_id")}
    return {ADMINS} | {teachers(c) for c in centers}


def _templates_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El profesorado del centro del propietario de cada plantilla (su profesor vinculado)."""
    owners = {o for s in snaps for o in s.values("owner_id")}
    if not owners:
        return set()
    centers = session.scalars(
        select(User.training_center_id)
        .join(LinkedAccount, LinkedAccount.user_id == User.id)
        .where(LinkedAccount.external_id.in_(owners), User.role == Role.TEACHER)
    )
    return {teachers(c) for c in centers if c}


def _linked_teacher_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """El profesorado del centro del profesor que vincula (o desvincula) su cuenta."""
    ids = {u for s in snaps for u in s.values("user_id")}
    if not ids:
        return set()
    centers = session.scalars(
        select(User.training_center_id).where(User.id.in_(ids), User.role == Role.TEACHER)
    )
    return {teachers(c) for c in centers if c}


def _backup_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    ids = {g for s in snaps for g in s.values("gateway_id")}
    centers = session.scalars(select(Gateway.training_center_id).where(Gateway.id.in_(ids))) if ids else []
    return {ADMINS} | {teachers(c) for c in centers if c}


def _devices_audience(session: Session, snaps: list[Snapshot]) -> set[str]:
    """La administración, el profesorado del centro y el alumnado con una reserva en
    curso de la maqueta.

    La administración, por la lista de gateways: cuenta los equipos de cada maqueta,
    y añadir o quitar uno no cambia el gateway.
    """
    from app.services.gateway_service import ongoing_reservations

    mockup_ids = {m for s in snaps for m in s.values("mockup_id")}
    if not mockup_ids:
        return set()
    students = session.scalars(
        ongoing_reservations(mockup_ids).with_only_columns(Reservation.student_id).distinct()
    )
    return {ADMINS} | {user(s) for s in students} | _center_teachers(session, mockup_ids)


#: Telemetría del heartbeat de los gateways: cambia en cada uno y no emite. Si el
#: heartbeat cambia la insignia visible, lo avisa ``gateway_service.record_heartbeat``.
GATEWAY_TELEMETRY = frozenset(
    {
        "last_seen_at",
        "uptime_seconds",
        "cpu_load",
        "free_memory",
        "tunnel_handshake_at",
        "tunnel_last_up_at",  # el último handshake, mientras el túnel funciona
        "heartbeat_interval_sent",
        "heartbeat_expected_gap",
        "config_error_at",  # se renueva en cada heartbeat mientras dura el error
        "backup_requested_at",
        "updated_at",
    }
)

# ── Reglas ────────────────────────────────────────────────────────────────────

register(
    Rule(
        Reservation,
        "reservation.changed",
        keys=("id", "student_id", "mockup_id"),
        ids=one("id", "reservation_id"),
        audience=_reservation_audience,
        columns=frozenset({"status", "slot_id", "mockup_id", "student_id"}),
    ),
    Rule(
        VmDeployment,
        "reservation.changed",
        keys=("reservation_id",),
        ids=one("reservation_id"),
        audience=_deployment_audience,
        # ``access_url`` solo importa presente o ausente; el evento no la lleva.
        columns=frozenset({"status", "access_url", "last_error", "reservation_id"}),
    ),
    Rule(
        LinkedAccount,
        "linked_account.changed",
        keys=("user_id", "provider"),
        ids=one("provider"),
        audience=_linked_account_audience,
        ignore=frozenset({"updated_at"}),
    ),
    Rule(
        PasswordOutbox,
        "linked_account.changed",
        keys=("user_id", "provider"),
        ids=one("provider"),
        audience=_linked_account_audience,
        columns=frozenset({"sealed", "last_error"}),
    ),
    Rule(
        Gateway,
        "gateway.changed",
        keys=("id", "training_center_id"),
        ids=one("id", "gateway_id"),
        audience=_gateway_audience,
        ignore=GATEWAY_TELEMETRY,
    ),
    Rule(
        GatewayBackup,
        "gateway.changed",
        keys=("gateway_id",),
        ids=one("gateway_id"),
        audience=_backup_audience,
        columns=frozenset({"reviewed_at", "manual_change"}),
    ),
    Rule(
        Mockup,
        "mockup.changed",
        keys=("id", "training_center_id"),
        ids=one("id", "mockup_id"),
        audience=_mockup_audience,
        ignore=frozenset({"updated_at"}),
    ),
    # Guardar la ficha sustituye sus textos, imágenes y recursos.
    *(
        Rule(part, "mockup.changed", keys=("mockup_id",), ids=one("mockup_id"), audience=_mockup_parts_audience)
        for part in (MockupTranslation, MockupImage, MockupResource)
    ),
    # Las franjas y su ocupación: el calendario de la maqueta lo ve todo el que
    # tiene sesión, y el evento solo lleva el id de la maqueta (público).
    Rule(
        AvailabilitySlot,
        "slots.changed",
        keys=("mockup_id",),
        ids=one("mockup_id"),
        audience=_everyone,
    ),
    Rule(
        Reservation,
        "slots.changed",
        keys=("mockup_id",),
        ids=one("mockup_id"),
        audience=_everyone,
        columns=frozenset({"status", "slot_id", "mockup_id"}),
    ),
    Rule(
        User,
        "user.changed",
        keys=("id", "role", "training_center_id"),
        ids=one("id", "user_id"),
        audience=_user_audience,
        columns=frozenset(
            {
                "first_name",
                "last_name",
                "email",
                "role",
                "locale",
                "is_active",
                "must_change_password",
                "training_center_id",
            }
        ),
    ),
    # El catálogo lo sincroniza isard-worker de una vez: un solo aviso, sin ids.
    Rule(
        IsardCatalogTemplate,
        "isard_templates.changed",
        keys=("owner_id",),
        ids=lambda _snap: {},
        audience=_templates_audience,
        ignore=frozenset({"synced_at"}),
    ),
    # Las plantillas de un profesor se ofrecen a su centro en cuanto su cuenta
    # de IsardVDI queda vinculada.
    Rule(
        LinkedAccount,
        "isard_templates.changed",
        keys=("user_id", "external_id"),
        # Solo si tiene (o tenía) usuario en IsardVDI.
        ids=lambda snap: {} if snap.values("external_id") else None,
        audience=_linked_teacher_audience,
        columns=frozenset({"external_id"}),
    ),
    Rule(
        MockupDevice,
        "mockup.devices_changed",
        keys=("mockup_id",),
        ids=one("mockup_id"),
        audience=_devices_audience,
        columns=frozenset({"name", "ip", "position", "reachable", "mockup_id"}),
    ),
    # Sin conexión, el estado de los equipos se vuelve desconocido; al asignar
    # o quitar el gateway, cambia de dónde sale.
    Rule(
        Gateway,
        "mockup.devices_changed",
        keys=("mockup_id",),
        ids=one("mockup_id"),
        audience=_devices_audience,
        columns=frozenset({"alert_offline_since", "mockup_id"}),
    ),
    # Copias de seguridad del servidor: las registra scripts/backup.sh al
    # terminar cada una (y se borran las más antiguas). Solo las ve la
    # administración; un solo aviso, sin ids.
    Rule(
        BackupRun,
        "backups.changed",
        keys=("id",),
        ids=lambda _snap: {},
        audience=to(ADMINS),
    ),
    # Historial de suplantaciones: solo lo ve la administración. Un solo aviso,
    # sin ids, al empezar o terminar una y con cada petición que se hace con su
    # token (la pantalla muestra cuántas lleva).
    *(
        Rule(model, "impersonations.changed", keys=("id",), ids=lambda _snap: {}, audience=to(ADMINS))
        for model in (ImpersonationSession, ImpersonationRequest)
    ),
)
