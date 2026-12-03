"""Orquestación del ciclo de vida de las máquinas virtuales de las reservas.

Un conciliador sin eventos: en cada ciclo compara el estado de las reservas con
el de ``vm_deployments`` y avanza lo que toque. Así no hay que enganchar el
servicio de reservas, y cualquier cambio (cancelaciones incluidas) se recoge
solo. Cada paso es idempotente y se confirma fila a fila, de modo que un fallo
en una máquina no bloquea a las demás ni deja el estado a medias.

Ciclo de vida de cada máquina::

    PENDING -> PROVISIONING -> READY -> CLEANING -> CLEANED
                   \\-> FAILED (se limpia y queda como FAILED)

El calendario (cuándo se crea, cuándo puede entrar el alumno y cuándo se
elimina) está en ``vm_schedule``.

Los fallos que afectan a toda la integración (IsardVDI caído o credenciales
rechazadas) no se cargan a ninguna máquina: abortan el ciclo y el worker
espera antes de reintentar.
"""

import logging
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import settings as app_settings
from app.integrations.isard import (
    GLOBAL_FAILURES,
    IsardClient,
    IsardError,
    IsardSettings,
)
from app.models import AvailabilitySlot, Mockup, Reservation, VmDeployment
from app.models.enums import DeploymentStatus as Status
from app.models.enums import ReservationStatus
from app.services import gateway_vpn, isard_catalog, notifications
from app.services.vm_schedule import Margins, access_from, access_until, aware

logger = logging.getLogger(__name__)

_BATCH = 25
_MAX_NOTIFY_ATTEMPTS = 5
_BACKOFF_BASE_SECONDS = 15
_BACKOFF_CAP_SECONDS = 120
_STOP_WAIT = timedelta(seconds=5)
# Estados de IsardVDI en los que la máquina ya no está encendida ni arrancando.
_IDLE_STATES = (None, "Stopped", "Failed")
# Estados en los que ya se está apagando: no se repite la orden de parada.
_STOPPING_STATES = ("Stopping", "Shutting-down")
_NAME_PREFIX = "remaket-"
_MANAGED_NAME = re.compile(rf"^{_NAME_PREFIX}([0-9a-fA-F-]{{36}})$")
# Estados en los que la fila todavía es responsable de su máquina en IsardVDI.
_OWNING = (Status.PENDING, Status.PROVISIONING, Status.READY, Status.CLEANING, Status.FAILED)


class DeploymentError(IsardError):
    """Fallo no reintentable de la orquestación (p. ej. maqueta sin plantilla)."""

    retryable = False


class GatewayAccessPending(IsardError):
    """El grupo del gateway de la maqueta aún no está al día en IsardVDI (el permiso de su VPN)."""

    retryable = True


class MockupUserPending(IsardError):
    """El usuario de IsardVDI de la maqueta aún no existe; el directorio lo creará."""

    retryable = True


def deployment_name(reservation_id: str) -> str:
    """Nombre único y determinista: permite localizar la máquina tras un corte."""
    return f"{_NAME_PREFIX}{reservation_id}"


def _backoff(attempts: int) -> timedelta:
    seconds = _BACKOFF_BASE_SECONDS * 2 ** max(attempts - 1, 0)
    return timedelta(seconds=min(seconds, _BACKOFF_CAP_SECONDS))


def _describe(exc: Exception) -> str:
    text = str(exc) or exc.__class__.__name__
    detail = getattr(exc, "detail", "")
    return (f"{text}: {detail}" if detail else text)[:500]


class DeploymentCycle:
    def __init__(
        self, db: Session, client: IsardClient, settings: IsardSettings, now: datetime
    ) -> None:
        self.db = db
        self.client = client
        self.settings = settings
        self.now = now
        self.margins = Margins.from_minutes(settings.lead_minutes, settings.grace_minutes)
        self.provision_timeout = timedelta(minutes=settings.provision_timeout_minutes)

    def run(self) -> None:
        self._reconcile_new()
        self._mark_cleanups()

        pending = self._ids(VmDeployment.status == Status.PENDING)
        self._process(pending, Status.PENDING, self._provision_new, self._on_provision_error)

        provisioning = self._ids(VmDeployment.status == Status.PROVISIONING)
        self._process(
            provisioning, Status.PROVISIONING, self._provision_running, self._on_provision_error
        )

        self._process(self._access_due(), Status.READY, self._open_access, self._on_notify_error)

        # Un FAILED con máquina creada también hay que limpiarlo en IsardVDI.
        to_clean = self._ids(
            or_(
                VmDeployment.status == Status.CLEANING,
                (VmDeployment.status == Status.FAILED)
                & VmDeployment.isard_deployment_id.isnot(None),
            )
        )
        self._process(to_clean, None, self._clean, self._on_clean_error)

        self._notify_failures()

    # ── Selección ─────────────────────────────────────────────────────────

    def _ids(self, *criteria) -> list[str]:
        rows = (
            self.db.query(VmDeployment.id)
            .filter(
                *criteria,
                or_(
                    VmDeployment.next_attempt_at.is_(None),
                    VmDeployment.next_attempt_at <= self.now,
                ),
            )
            .order_by(VmDeployment.created_at)
            .limit(_BATCH)
            .all()
        )
        return [r[0] for r in rows]

    def _access_due(self) -> list[str]:
        """Máquinas listas cuyo alumno aún no tiene acceso y cuya franja se acerca."""
        horizon = self.now + self.margins.lead
        rows = (
            self.db.query(VmDeployment.id)
            .join(Reservation, VmDeployment.reservation_id == Reservation.id)
            .join(AvailabilitySlot, Reservation.slot_id == AvailabilitySlot.id)
            .filter(
                VmDeployment.status == Status.READY,
                VmDeployment.access_notified_at.is_(None),
                VmDeployment.notify_attempts < _MAX_NOTIFY_ATTEMPTS,
                AvailabilitySlot.starts_at <= horizon,
                or_(
                    VmDeployment.next_attempt_at.is_(None),
                    VmDeployment.next_attempt_at <= self.now,
                ),
            )
            .order_by(AvailabilitySlot.starts_at)
            .limit(_BATCH)
            .all()
        )
        return [r[0] for r in rows]

    def _process(
        self,
        ids: list[str],
        expected: Status | None,
        handler: Callable[[VmDeployment], None],
        on_error: Callable[[VmDeployment, Exception], None],
    ) -> None:
        for dep_id in ids:
            dep = self._lock(dep_id)
            if dep is None or (expected is not None and dep.status != expected):
                self.db.rollback()
                continue
            try:
                handler(dep)
                self.db.commit()
            except GLOBAL_FAILURES:
                # IsardVDI caído o credenciales rechazadas: no es culpa de esta
                # máquina. Se aborta el ciclo sin gastar sus reintentos.
                self.db.rollback()
                raise
            except Exception as exc:  # noqa: BLE001 - un fallo no debe parar el ciclo
                self.db.rollback()
                if not isinstance(exc, IsardError):
                    logger.exception("Error inesperado procesando el deployment %s", dep_id)
                dep = self.db.get(VmDeployment, dep_id)
                if dep is not None:
                    on_error(dep, exc)
                    self.db.commit()

    def _lock(self, dep_id: str) -> VmDeployment | None:
        return (
            self.db.query(VmDeployment)
            .filter(VmDeployment.id == dep_id)
            .options(
                selectinload(VmDeployment.reservation).selectinload(Reservation.slot),
                selectinload(VmDeployment.reservation).selectinload(Reservation.mockup),
                selectinload(VmDeployment.reservation).selectinload(Reservation.student),
            )
            .with_for_update(skip_locked=True)
            .first()
        )

    # ── Detección de trabajo ──────────────────────────────────────────────

    def _reconcile_new(self) -> None:
        """Crea el registro de las reservas que entran en la ventana de creación."""
        horizon = self.now + self.margins.lead
        rows = (
            self.db.query(Reservation.id)
            .join(AvailabilitySlot, Reservation.slot_id == AvailabilitySlot.id)
            .join(Mockup, Reservation.mockup_id == Mockup.id)
            .outerjoin(VmDeployment, VmDeployment.reservation_id == Reservation.id)
            .filter(
                VmDeployment.id.is_(None),
                Reservation.status != ReservationStatus.CANCELLED,
                AvailabilitySlot.is_cancelled.is_(False),
                Mockup.isard_template_id.isnot(None),
                AvailabilitySlot.starts_at <= horizon,
                AvailabilitySlot.ends_at > self.now,
            )
            .order_by(AvailabilitySlot.starts_at)
            .limit(_BATCH)
            .all()
        )
        for (reservation_id,) in rows:
            self.db.add(VmDeployment(reservation_id=reservation_id, status=Status.PENDING))
            try:
                self.db.commit()
            except IntegrityError:
                self.db.rollback()

    def _mark_cleanups(self) -> None:
        active = (
            self.db.query(VmDeployment)
            .filter(VmDeployment.status.in_((Status.PROVISIONING, Status.READY)))
            .options(
                selectinload(VmDeployment.reservation).selectinload(Reservation.slot),
            )
            .all()
        )
        for dep in active:
            if self._cleanup_due(dep.reservation):
                dep.status = Status.CLEANING
                dep.access_url = None  # el acceso termina: el enlace deja de mostrarse
                dep.next_attempt_at = None
                dep.attempts = 0
        self.db.commit()

    def _cleanup_due(self, reservation: Reservation) -> bool:
        """¿Hay que cortar ya el acceso y eliminar la máquina de esta reserva?"""
        if reservation.status == ReservationStatus.CANCELLED or reservation.slot.is_cancelled:
            return True
        if self.now < aware(reservation.slot.ends_at):
            return False
        return self.now >= access_until(self.db, reservation, self.margins)

    def _deadline(self, dep: VmDeployment) -> datetime:
        """Hasta cuándo se insiste en tener lista la máquina antes de darla por fallida."""
        reservation = dep.reservation
        since = max(aware(reservation.slot.starts_at), aware(dep.created_at or self.now))
        return min(since + self.provision_timeout, aware(reservation.slot.ends_at))

    # ── Pasos ─────────────────────────────────────────────────────────────

    def _provision_new(self, dep: VmDeployment) -> None:
        reservation = dep.reservation
        if (
            reservation.status == ReservationStatus.CANCELLED
            or reservation.slot.is_cancelled
            or self.now >= aware(reservation.slot.ends_at)
        ):
            dep.status = Status.CLEANED
            dep.cleaned_at = self.now
            return
        mockup = reservation.mockup
        if not mockup.isard_template_id:
            raise DeploymentError("La maqueta no tiene plantilla de IsardVDI")
        if not mockup.isard_user_id:
            raise MockupUserPending("La maqueta todavía no tiene usuario en IsardVDI")
        gateway = mockup.gateway
        if gateway is not None and not gateway_vpn.isard_synced(gateway):
            # IsardVDI aplica el permiso de la Remote VPN al arrancar la máquina: sin él, no
            # llegaría a la maqueta en toda la sesión. Se espera a que el directorio ponga al
            # día el grupo del gateway, pero no más allá del inicio de la franja.
            if self.now < aware(reservation.slot.starts_at):
                raise GatewayAccessPending("El grupo del gateway de la maqueta aún no está al día en IsardVDI")
            logger.warning(
                "Deployment %s: se crea sin el permiso del gateway %s (su grupo no está al día)",
                dep.id, gateway.name,
            )

        name = deployment_name(reservation.id)
        # Si un intento anterior creó la máquina pero no llegó a anotarlo, se reutiliza.
        # La máquina es del usuario de la maqueta: así cada maqueta tiene su red.
        isard_id = self.client.find_deployment_id(name) or self.client.create_deployment(
            name, mockup.isard_template_id, f"Reserva {reservation.id}", owner_id=mockup.isard_user_id
        )
        dep.isard_deployment_id = isard_id
        dep.status = Status.PROVISIONING
        dep.provisioning_started_at = self.now
        dep.attempts = 0
        dep.next_attempt_at = None
        dep.last_error = None

    def _provision_running(self, dep: VmDeployment) -> None:
        started = aware(dep.provisioning_started_at or self.now)
        if self.now >= aware(dep.reservation.slot.ends_at):
            raise DeploymentError("La máquina no estuvo lista antes de terminar la reserva")
        if self.now >= started + self.provision_timeout:
            raise DeploymentError("La máquina no arrancó en el tiempo previsto")
        assert dep.isard_deployment_id is not None
        state = self.client.get_deployment_state(dep.isard_deployment_id)
        if state.status == "Started":
            # Arrancada pero todavía invisible: el acceso se abre a su hora.
            dep.status = Status.READY
            dep.provisioned_at = self.now
            dep.attempts = 0
            dep.next_attempt_at = None
            dep.last_error = None
        elif state.status == "Stopped":
            self.client.start_deployment(dep.isard_deployment_id)
        elif state.status == "Failed":
            raise DeploymentError("IsardVDI no pudo arrancar la máquina")
        # Cualquier otro estado es transitorio (creándose, arrancando): se espera.

    def _open_access(self, dep: VmDeployment) -> None:
        """Abre el acceso cuando le toca al alumno y le envía el enlace.

        El enlace se guarda (y se confirma) antes de enviar el correo: el
        alumno y el profesorado lo tienen en ReMaKET aunque el correo falle.
        Si el envío falla, en el siguiente intento solo se reenvía el correo.
        """
        reservation = dep.reservation
        if dep.access_url is None:
            if self.now < access_from(self.db, reservation, self.margins):
                return
            assert dep.isard_deployment_id is not None
            self.client.set_visible(dep.isard_deployment_id, True)
            token = self.client.get_viewer_token(dep.isard_deployment_id)
            dep.access_url = self.client.viewer_url(token)
            self.db.commit()
        notifications.send_vm_access(
            reservation,
            vm_url=dep.access_url,
            mockup_url=f"{app_settings.web_url}/mockups/{reservation.mockup.slug}",
        )
        dep.access_notified_at = self.now
        dep.next_attempt_at = None

    def _clean(self, dep: VmDeployment) -> None:
        isard_id = dep.isard_deployment_id
        if isard_id and self.client.deployment_exists(isard_id):
            if not self._stop_and_delete(isard_id):
                dep.next_attempt_at = self.now + _STOP_WAIT
                return
        if isard_id:
            self.client.purge_recycle_bin(deployment_name(dep.reservation_id))
        dep.isard_deployment_id = None
        dep.access_url = None
        dep.next_attempt_at = None
        if dep.status == Status.CLEANING:
            dep.status = Status.CLEANED
            dep.cleaned_at = self.now

    def _stop_and_delete(self, isard_id: str) -> bool:
        """Oculta, para y elimina. Devuelve False si hay que esperar a que se pare.

        Lo que corta el acceso es **ocultar** la máquina: oculta, su enlace
        directo responde 404; visible, el enlace la vuelve a arrancar aunque
        esté parada. Por eso ocultarla no es opcional: si falla, no se sigue y
        se reintenta más tarde. IsardVDI no elimina una máquina encendida.
        """
        state = self.client.get_deployment_state(isard_id)
        if state.visible or state.status not in _IDLE_STATES:
            self.client.set_visible(isard_id, False, stop=True)
        status = self.client.get_deployment_state(isard_id).status
        if status not in _IDLE_STATES:
            if status not in _STOPPING_STATES:
                self.client.stop_deployment(isard_id)
            return False
        self.client.delete_deployment(isard_id)
        return True

    # ── Barrido de máquinas huérfanas ─────────────────────────────────────

    def sweep_orphans(self) -> int:
        """Elimina de IsardVDI las máquinas de Remaket que ninguna reserva reclama.

        Recorre los deployments ``remaket-<reserva>`` de la cuenta técnica y
        elimina los que no correspondan a una fila que aún sea responsable de
        su máquina (por ejemplo, tras restaurar una copia de la base de datos o
        por un fallo a mitad de limpieza). Una máquina encendida se para en
        este barrido y se elimina en el siguiente.
        """
        removed = 0
        for deployment in self.client.list_deployments():
            match = _MANAGED_NAME.match(deployment.name)
            if match is None or self._is_owned(match.group(1), deployment.id):
                continue
            logger.warning("Máquina huérfana en IsardVDI: %s", deployment.name)
            try:
                if self._stop_and_delete(deployment.id):
                    self.client.purge_recycle_bin(deployment.name)
                    removed += 1
            except GLOBAL_FAILURES:
                raise
            except IsardError as exc:
                logger.warning("No se pudo eliminar %s: %s", deployment.name, exc)
        return removed

    def _is_owned(self, reservation_id: str, isard_id: str) -> bool:
        dep = (
            self.db.query(VmDeployment)
            .filter(VmDeployment.reservation_id == reservation_id)
            .first()
        )
        if dep is None or dep.status not in _OWNING:
            return False
        # Una fila PENDING puede estar creándola ahora mismo; si no, debe ser la suya.
        return dep.status == Status.PENDING or dep.isard_deployment_id == isard_id

    # ── Catálogo de plantillas ────────────────────────────────────────────

    def sync_catalog(self) -> int:
        return isard_catalog.sync(self.db, self.client.list_templates(), now=self.now)

    # ── Avisos de fallo ───────────────────────────────────────────────────

    def _notify_failures(self) -> None:
        """Avisa una sola vez de cada máquina fallida o de un acceso no entregado."""
        rows = (
            self.db.query(VmDeployment)
            .filter(
                VmDeployment.failure_notified_at.is_(None),
                or_(
                    VmDeployment.status == Status.FAILED,
                    (VmDeployment.status == Status.READY)
                    & VmDeployment.access_notified_at.is_(None)
                    & (VmDeployment.notify_attempts >= _MAX_NOTIFY_ATTEMPTS),
                ),
            )
            .options(
                selectinload(VmDeployment.reservation).selectinload(Reservation.slot),
                selectinload(VmDeployment.reservation).selectinload(Reservation.mockup),
                selectinload(VmDeployment.reservation).selectinload(Reservation.student),
            )
            .limit(_BATCH)
            .all()
        )
        for dep in rows:
            # Se marca antes de enviar: mejor un aviso perdido que una avalancha.
            dep.failure_notified_at = self.now
            self.db.commit()
            if dep.status == Status.FAILED:
                notifications.notify_vm_failed(self.db, dep.reservation, dep.last_error)
            else:
                notifications.notify_vm_access_undelivered(
                    self.db, dep.reservation, dep.last_error
                )

    # ── Gestión de errores ────────────────────────────────────────────────

    def _on_provision_error(self, dep: VmDeployment, exc: Exception) -> None:
        dep.attempts += 1
        dep.last_error = _describe(exc)
        expired = self.now >= self._deadline(dep)
        if not getattr(exc, "retryable", True) or expired:
            dep.status = Status.FAILED
            dep.next_attempt_at = None
            logger.error("Deployment %s fallido: %s", dep.id, dep.last_error)
        else:
            dep.next_attempt_at = self.now + _backoff(dep.attempts)
            logger.warning("Deployment %s reintentará: %s", dep.id, dep.last_error)

    def _on_notify_error(self, dep: VmDeployment, exc: Exception) -> None:
        dep.notify_attempts += 1
        dep.last_error = f"Envío del acceso: {_describe(exc)}"
        dep.next_attempt_at = self.now + _backoff(dep.notify_attempts)
        if dep.notify_attempts >= _MAX_NOTIFY_ATTEMPTS:
            logger.error("No se pudo dar acceso al alumno del deployment %s", dep.id)

    def _on_clean_error(self, dep: VmDeployment, exc: Exception) -> None:
        dep.attempts += 1
        dep.last_error = f"Limpieza: {_describe(exc)}"
        dep.next_attempt_at = self.now + _backoff(dep.attempts)
        logger.warning("Limpieza del deployment %s pendiente: %s", dep.id, dep.last_error)


def _cycle(
    db: Session, client: IsardClient, settings: IsardSettings, now: datetime | None
) -> DeploymentCycle:
    return DeploymentCycle(db, client, settings, now or datetime.now(timezone.utc))


def run_cycle(
    db: Session,
    client: IsardClient,
    settings: IsardSettings,
    now: datetime | None = None,
) -> None:
    _cycle(db, client, settings, now).run()


def sync_catalog(
    db: Session, client: IsardClient, settings: IsardSettings, now: datetime | None = None
) -> int:
    return _cycle(db, client, settings, now).sync_catalog()


def sweep_orphans(
    db: Session, client: IsardClient, settings: IsardSettings, now: datetime | None = None
) -> int:
    return _cycle(db, client, settings, now).sweep_orphans()
