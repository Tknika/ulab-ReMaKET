"""Sincronización del directorio de Remaket con su categoría de IsardVDI.

Remaket es la fuente de verdad; el worker, Manager de la categoría, hace que
IsardVDI coincida con ella:

- **Grupos**: uno por centro, uno por maqueta y uno para la administración.
  Se enlazan por ``external_gid`` (``center:<id>``, ``mockup:<id>``,
  ``admins``) y se marcan con ``external_app_id`` para no tocar nada que no
  haya creado Remaket. Si cambia el nombre del centro o de la maqueta, se
  renombra el grupo.
- **Profesorado y administración**: cada profesor con centro tiene una cuenta
  ``advanced`` en el grupo de su centro; cada administrador, una ``manager``.
  El nombre de usuario es su email y la contraseña, la de Remaket, que llega
  cifrada desde la API (``password_outbox``). Cambiar de centro o de rol se
  sincroniza; cambiar de email recrea la cuenta (IsardVDI no permite cambiar
  el nombre de usuario) y le traspasa las plantillas.
- **Bajas**: la cuenta se desactiva, nunca se borra, y sus plantillas pasan a
  la cuenta del worker para que las maquetas que las usan sigan funcionando.
- **Gateways**: cada gateway tiene un grupo (``gateway:<id>``) con el que un
  admin de IsardVDI comparte su Remote VPN. El único miembro del grupo, como
  grupo secundario, es el usuario de la maqueta a la que está asignado el
  gateway: así solo las máquinas de esa maqueta llegan a ella. Al reasignar el
  gateway, cambia el miembro; IsardVDI aplica el permiso al arrancar cada
  máquina, y ReMaKET no reasigna un gateway con una reserva en curso.
- **Maquetas**: cada una tiene un usuario propio, cuyo nombre es el slug de la
  maqueta (el mismo de su URL en Remaket), sin contraseña conocida, a cuyo
  nombre se crean las máquinas de sus reservas. Así cada maqueta física puede
  tener su red aislada. Se reconocen por estar en el grupo de su maqueta, no
  por su nombre; nunca chocan con el profesorado, cuyo usuario es un email.

Hay dos ritmos: en cada vuelta solo lo urgente (contraseñas en cola, maquetas o
usuarios nuevos); cada ``ISARD_DIRECTORY_INTERVAL_SECONDS``, un repaso completo
que corrige cualquier diferencia.
"""

import logging
import secrets
from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import delete, update
from sqlalchemy.orm import Session, selectinload

from app.integrations.isard import (
    EXTERNAL_APP_ID,
    GLOBAL_FAILURES,
    IsardClient,
    IsardError,
    IsardGroup,
    IsardSettings,
    IsardUser,
)
from app.models import Gateway, LinkedAccount, Mockup, PasswordOutbox, TrainingCenter, User
from app.models.enums import LinkedAccountStatus as Linked
from app.models.enums import Role
from app.queries import full_name
from app.sealing import SealingError, unseal
from app.services import gateway_vpn
from app.services.linked_accounts import PROVIDER, eligible, ensure_account

logger = logging.getLogger(__name__)

ADMINS_GID = "admins"
ADMINS_GROUP_NAME = "Administración ReMaKET"
_MAX_USERNAME = 48
_MAX_PASSWORD_ATTEMPTS = 5
_BATCH = 25


def center_gid(center_id: str) -> str:
    return f"center:{center_id}"


def mockup_gid(mockup_id: str) -> str:
    return f"mockup:{mockup_id}"


def mockup_username(mockup: Mockup, attempt: int = 1) -> str:
    """El slug de la maqueta: legible e inmutable (no cambia al renombrarla).

    Si ese nombre ya lo usa alguien ajeno a la maqueta, se prueba con ``-2``,
    ``-3``…, como hace Remaket con los slugs repetidos.
    """
    suffix = "" if attempt == 1 else f"-{attempt}"
    name = f"{mockup.slug}{suffix}"
    if len(name) <= _MAX_USERNAME:
        return name
    return f"{mockup.slug[: _MAX_USERNAME - 9 - len(suffix)].rstrip('-')}-{mockup.id[:8]}{suffix}"


def _random_password() -> str:
    # Cumple cualquier política razonable (mayúscula, minúscula, dígito, símbolo).
    return f"{secrets.token_urlsafe(24)}Aa1!"


def _isard_role(user: User) -> str:
    return "manager" if user.role == Role.ADMIN else "advanced"


def _short(exc: Exception) -> str:
    detail = getattr(exc, "detail", "")
    return (f"{exc}: {detail}" if detail else str(exc) or exc.__class__.__name__)[:500]


class Directory:
    def __init__(
        self, db: Session, client: IsardClient, settings: IsardSettings, now: datetime
    ) -> None:
        self.db = db
        self.client = client
        self.settings = settings
        self.now = now
        self._groups: dict[str, IsardGroup] | None = None
        self._users: dict[str, IsardUser] | None = None

    # ── Estado de IsardVDI (se carga una vez por vuelta, si hace falta) ───

    @property
    def groups(self) -> dict[str, IsardGroup]:
        """Grupos de Remaket por ``external_gid``."""
        if self._groups is None:
            self._groups = {
                g.external_gid: g
                for g in self.client.list_groups()
                if g.external_app_id == EXTERNAL_APP_ID and g.external_gid
            }
        return self._groups

    @property
    def users(self) -> dict[str, IsardUser]:
        if self._users is None:
            self._users = {u.id: u for u in self.client.list_users()}
        return self._users

    def _user_by_username(self, username: str) -> IsardUser | None:
        return next((u for u in self.users.values() if u.username == username), None)

    def _remember(self, user: IsardUser) -> None:
        self.users[user.id] = user

    def _create_user(self, *, username: str, name: str, email: str, role: str, group_id: str,
                     password: str) -> str:
        """Crea el usuario y lo anota en la vista de esta vuelta."""
        user_id = self.client.create_user(
            username=username, name=name, email=email, role=role, group_id=group_id,
            password=password,
        )
        self._remember(IsardUser(user_id, username, name, email, role, group_id, True, ()))
        return user_id

    def _update_user(self, user_id: str, **fields) -> None:
        """Actualiza el usuario y la vista de esta vuelta (la contraseña no se guarda)."""
        self.client.update_user(user_id, **fields)
        cached = self.users.get(user_id)
        if cached is not None:
            known = {k: v for k, v in fields.items() if k in ("name", "email", "role", "group", "active")}
            self.users[user_id] = replace(cached, **known)

    # ── Entradas ──────────────────────────────────────────────────────────

    def needs_attention(self) -> bool:
        """¿Hay algo urgente (sin esperar al repaso completo)?"""
        if self.db.query(PasswordOutbox.id).filter(self._outbox_due()).first():
            return True
        if (
            self.db.query(Mockup.id)
            .filter(Mockup.isard_template_id.isnot(None), Mockup.isard_user_id.is_(None))
            .first()
        ):
            return True
        if any(not gateway_vpn.isard_synced(g) for g in self._gateways()):
            return True
        return False

    def run(self, *, full: bool) -> None:
        if full:
            self.reconcile_groups()
        self.reconcile_mockups(only_missing=not full)
        self.reconcile_gateways(only_missing=not full)
        self.apply_passwords()
        if full:
            self.reconcile_people()

    # ── Grupos ────────────────────────────────────────────────────────────

    def group_for(self, gid: str, name: str) -> str:
        """Identificador del grupo ``gid``, creándolo si no existe."""
        group = self.groups.get(gid)
        if group is None:
            group_id = self.client.create_group(name, gid, "Grupo gestionado por ReMaKET")
            group = IsardGroup(id=group_id, name=name, external_app_id=EXTERNAL_APP_ID, external_gid=gid)
            self.groups[gid] = group
        elif group.name != name:
            self.client.rename_group(group.id, name)
            self.groups[gid] = IsardGroup(group.id, name, group.external_app_id, gid)
        return group.id

    def _center_group(self, center: TrainingCenter) -> str:
        return self.group_for(center_gid(center.id), center.name)

    def _admins_group(self) -> str:
        return self.group_for(ADMINS_GID, ADMINS_GROUP_NAME)

    def reconcile_groups(self) -> None:
        wanted = {ADMINS_GID: ADMINS_GROUP_NAME}
        for center in self.db.query(TrainingCenter).all():
            wanted[center_gid(center.id)] = center.name
        for mockup in self.db.query(Mockup).all():
            wanted[mockup_gid(mockup.id)] = mockup.name
        for gateway in self.db.query(Gateway).all():
            wanted[gateway_vpn.isard_group_gid(gateway.id)] = gateway_vpn.isard_group_name(gateway)
        for gid, name in wanted.items():
            self._guard(f"grupo {gid}", self.group_for, gid, name)
        # Grupos de centros, maquetas o gateways que ya no existen: se borran si nadie
        # los tiene como principal. A quien los tenga como secundario (el usuario de la
        # maqueta de un gateway borrado) se le quitan antes, porque IsardVDI no lo hace
        # al borrar el grupo y su usuario quedaría apuntando a un grupo inexistente.
        in_use = {u.group for u in self.users.values()}
        for gid, group in list(self.groups.items()):
            if gid in wanted or group.id in in_use:
                continue
            for user in list(self.users.values()):
                if group.id in user.secondary_groups:
                    self._guard(f"quitar {user.username} de {gid}", self._set_secondary, user, group.id, False)
            if any(group.id in u.secondary_groups for u in self.users.values()):
                continue  # no se ha podido quitar a alguien: se reintenta en otra vuelta
            self._guard(f"borrar grupo {gid}", self._delete_group, gid, group.id)

    def _delete_group(self, gid: str, group_id: str) -> None:
        self.client.delete_group(group_id)
        self.groups.pop(gid, None)

    # ── Usuarios de las maquetas ──────────────────────────────────────────

    def reconcile_mockups(self, *, only_missing: bool) -> None:
        query = self.db.query(Mockup)
        if only_missing:
            query = query.filter(
                Mockup.isard_template_id.isnot(None), Mockup.isard_user_id.is_(None)
            )
        mockups = query.all()
        known: set[str] = set()
        for mockup in mockups:
            user_id = self._guard(f"usuario de la maqueta {mockup.slug}", self._mockup_user, mockup)
            if user_id:
                known.add(user_id)
                if mockup.isard_user_id != user_id:
                    mockup.isard_user_id = user_id
                    self.db.commit()
        if only_missing:
            return
        # Usuarios de maquetas borradas (los que siguen en un grupo de maqueta): se desactivan.
        mockup_groups = {g.id for gid, g in self.groups.items() if gid.startswith("mockup:")}
        for user in list(self.users.values()):
            if user.group in mockup_groups and user.id not in known and user.active:
                self._guard(f"desactivar {user.username}", self._update_user, user.id, active=False)

    def _mockup_user(self, mockup: Mockup) -> str:
        group_id = self.group_for(mockup_gid(mockup.id), mockup.name)
        user = self.users.get(mockup.isard_user_id or "")
        attempt = 1
        while user is None:
            username = mockup_username(mockup, attempt)
            taken = self._user_by_username(username)
            if taken is None:
                return self._create_user(
                    username=username,
                    name=mockup.name,
                    email="",
                    role="user",
                    group_id=group_id,
                    password=_random_password(),  # nadie la conoce: no se inicia sesión con él
                )
            if taken.group == group_id:
                user = taken  # creado en una vuelta anterior que no llegó a anotarlo
            else:
                attempt += 1  # el nombre es de otra persona: no se toca
        changes = {}
        if user.name != mockup.name:
            changes["name"] = mockup.name
        if user.group != group_id:
            changes["group"] = group_id
        if not user.active:
            changes["active"] = True
        if changes:
            self._update_user(user.id, **changes)
        return user.id

    # ── Grupos de los gateways ────────────────────────────────────────────

    def _gateways(self) -> list[Gateway]:
        return self.db.query(Gateway).options(selectinload(Gateway.mockup)).all()

    def reconcile_gateways(self, *, only_missing: bool) -> None:
        for gateway in self._gateways():
            if only_missing and gateway_vpn.isard_synced(gateway):
                continue
            self._guard(f"grupo del gateway {gateway.name}", self._sync_gateway, gateway)

    def _set_secondary(self, user: IsardUser, group_id: str, member: bool) -> None:
        if member:
            self.client.add_secondary_group(user.id, group_id)
            groups = (*user.secondary_groups, group_id)
        else:
            self.client.remove_secondary_group(user.id, group_id)
            groups = tuple(g for g in user.secondary_groups if g != group_id)
        self.users[user.id] = replace(user, secondary_groups=groups)

    def _sync_gateway(self, gateway: Gateway) -> None:
        group_id = self.group_for(
            gateway_vpn.isard_group_gid(gateway.id), gateway_vpn.isard_group_name(gateway)
        )
        wanted = gateway_vpn.expected_member(gateway)
        # Solo puede estar el usuario de la maqueta asignada: cualquier otro se quita.
        for user in list(self.users.values()):
            if group_id in user.secondary_groups and user.id != wanted:
                self._set_secondary(user, group_id, member=False)
        if wanted is not None:
            user = self.users.get(wanted)
            if user is None:
                # El usuario de la maqueta aún no existe en IsardVDI: lo crea
                # reconcile_mockups y se completa en otra vuelta.
                logger.info("Gateway %s: el usuario de su maqueta aún no está en IsardVDI", gateway.name)
                wanted = None
            elif group_id not in user.secondary_groups:
                self._set_secondary(user, group_id, member=True)
        if (gateway.isard_group_id, gateway.isard_member_id) != (group_id, wanted):
            gateway.isard_group_id = group_id
            gateway.isard_member_id = wanted
            self.db.commit()

    # ── Contraseñas en cola ───────────────────────────────────────────────

    def _outbox_due(self):
        return (PasswordOutbox.provider == PROVIDER) & (
            PasswordOutbox.next_attempt_at.is_(None) | (PasswordOutbox.next_attempt_at <= self.now)
        )

    def apply_passwords(self) -> int:
        """Aplica en IsardVDI las contraseñas en cola y las borra.

        Mientras el worker aplica una, la API puede sustituirla por otra más
        reciente en la misma fila (``linked_accounts.queue_password``). Por eso
        el worker solo toca la fila si aún guarda la contraseña que ha leído
        (``_same``): si no, la deja como está y la nueva se aplica en el
        siguiente ciclo.
        """
        rows = (
            self.db.query(PasswordOutbox)
            .filter(self._outbox_due())
            .options(selectinload(PasswordOutbox.user))
            .order_by(PasswordOutbox.created_at)
            .limit(_BATCH)
            .all()
        )
        applied = 0
        for row in rows:
            row_id, sealed, user = row.id, row.sealed, row.user
            if not eligible(user):
                self._discard(row_id, sealed)
                self.db.commit()
                continue
            account = self._account(user)
            try:
                password = unseal(self.settings.password_private_key.get_secret_value(), sealed)
            except SealingError:
                logger.error("No se pudo descifrar una contraseña: revisa el par de claves")
                self._fail(account, row_id, sealed, "Las claves de cifrado de la API y del worker no coinciden")
                continue
            try:
                self._sync_account(user, account, password)
            except GLOBAL_FAILURES:
                self.db.rollback()
                raise
            except IsardError as exc:
                self.db.rollback()
                self._retry_or_fail(user, row_id, sealed, exc)
                continue
            self._discard(row_id, sealed)
            self.db.commit()
            applied += 1
        return applied

    @staticmethod
    def _same(row_id: str, sealed: str):
        """La fila, si aún guarda la contraseña que leyó el worker."""
        return (PasswordOutbox.id == row_id) & (PasswordOutbox.sealed == sealed)

    def _discard(self, row_id: str, sealed: str) -> bool:
        """Borra la contraseña de la cola si no ha llegado otra. ¿La ha borrado?"""
        result = self.db.execute(
            delete(PasswordOutbox)
            .where(self._same(row_id, sealed))
            .execution_options(synchronize_session=False)
        )
        return result.rowcount > 0

    def _retry_or_fail(self, user: User, row_id: str, sealed: str, exc: IsardError) -> None:
        error = _short(exc)
        # Bloquea la fila hasta el commit: la API espera para sustituirla.
        attempts = self.db.execute(
            update(PasswordOutbox)
            .where(self._same(row_id, sealed))
            .values(attempts=PasswordOutbox.attempts + 1, last_error=error)
            .returning(PasswordOutbox.attempts)
            .execution_options(synchronize_session=False)
        ).scalar()
        if attempts is None:  # llegó otra contraseña: se aplicará en el siguiente ciclo
            self.db.commit()
            return
        if not exc.retryable or attempts >= _MAX_PASSWORD_ATTEMPTS:
            logger.warning("Cuenta de IsardVDI de %s no sincronizada: %s", user.email, error)
            self._fail(self._account(user), row_id, sealed, error)
            return
        self.db.execute(
            update(PasswordOutbox)
            .where(PasswordOutbox.id == row_id)
            .values(next_attempt_at=self.now + timedelta(seconds=15 * 2**attempts))
            .execution_options(synchronize_session=False)
        )
        self.db.commit()

    def _fail(self, account: LinkedAccount, row_id: str, sealed: str, error: str) -> None:
        # No se guarda una contraseña que no se puede aplicar. Si ya llegó
        # otra, se queda en la cola y la cuenta no pasa a error por la vieja.
        if self._discard(row_id, sealed):
            account.status = Linked.ERROR
            account.last_error = error
        self.db.commit()

    def _account(self, user: User) -> LinkedAccount:
        return ensure_account(self.db, user.id)

    def _target_group(self, user: User) -> str:
        if user.role == Role.ADMIN:
            return self._admins_group()
        return self._center_group(user.training_center)

    def _sync_account(self, user: User, account: LinkedAccount, password: str) -> None:
        """Crea o actualiza la cuenta con esta contraseña. Queda vinculada."""
        group_id = self._target_group(user)
        fields = {
            "name": full_name(user),
            "email": user.email,
            "role": _isard_role(user),
            "group": group_id,
        }
        current = self.users.get(account.external_id or "")
        if current is not None and current.username != user.email:
            # Cambio de email: cuenta nueva con el email nuevo; la antigua se retira.
            self._replace_account(account, current, user, fields, password)
        else:
            current = current or self._user_by_username(user.email)
            if current is None:
                account.external_id = self._create_user(
                    username=user.email, password=password, group_id=group_id,
                    name=fields["name"], email=user.email, role=fields["role"],
                )
            else:
                self._update_user(current.id, password=password, active=True, **fields)
                account.external_id = current.id
        account.username = user.email
        account.status = Linked.LINKED
        account.last_error = None
        account.last_synced_at = self.now

    def _replace_account(
        self, account: LinkedAccount, old: IsardUser, user: User, fields: dict, password: str
    ) -> None:
        existing = self._user_by_username(user.email)
        if existing is None:
            new_id = self._create_user(
                username=user.email, password=password, group_id=fields["group"],
                name=fields["name"], email=user.email, role=fields["role"],
            )
        else:
            new_id = existing.id
            self._update_user(new_id, password=password, active=True, **fields)
        self.client.migrate_templates(old.id, new_id)
        self._update_user(old.id, active=False)
        account.external_id = new_id

    # ── Repaso completo de las cuentas ────────────────────────────────────

    def reconcile_people(self) -> None:
        linked_ids = {
            a.user_id
            for a in self.db.query(LinkedAccount.user_id).filter(LinkedAccount.provider == PROVIDER)
        }
        candidates = (
            self.db.query(User)
            .filter(User.is_active.is_(True), User.role.in_((Role.TEACHER, Role.ADMIN)))
            .all()
        )
        for user in candidates:
            if eligible(user) and user.id not in linked_ids:
                ensure_account(self.db, user.id)
        self.db.commit()

        accounts = (
            self.db.query(LinkedAccount)
            .filter(LinkedAccount.provider == PROVIDER)
            .options(selectinload(LinkedAccount.user))
            .all()
        )
        for account in accounts:
            self._guard(f"cuenta {account.username or account.user_id}", self._reconcile_account, account)
            self.db.commit()

    def _reconcile_account(self, account: LinkedAccount) -> None:
        user = account.user
        current = self.users.get(account.external_id or "")
        if not eligible(user):
            if current is not None and current.active:
                # Sus plantillas pasan a la cuenta del worker: las maquetas siguen funcionando.
                self.client.migrate_templates(current.id, self.client.user_id)
                self._update_user(current.id, active=False)
            if user is None:
                self.db.delete(account)  # el usuario se borró: ya no hace falta la fila
            else:
                account.status = Linked.DISABLED
            return

        if account.external_id and current is None:
            # La borraron a mano en IsardVDI: se recreará con la próxima contraseña.
            account.external_id = None
        if current is None:
            if account.status != Linked.ERROR:
                account.status = Linked.NEEDS_PASSWORD
            return

        group_id = self._target_group(user)
        wanted = {
            "name": full_name(user),
            "email": user.email,
            "role": _isard_role(user),
            "group": group_id,
        }
        if current.username != user.email:
            # Cambio de email sin contraseña a mano: cuenta nueva con una
            # aleatoria; se sincronizará con la de Remaket en el próximo login.
            self._replace_account(account, current, user, wanted, _random_password())
            account.username = user.email
            account.status = Linked.NEEDS_PASSWORD
            return
        changes = {k: v for k, v in wanted.items() if getattr(current, k) != v}
        if not current.active:
            changes["active"] = True
        if changes:
            self._update_user(current.id, **changes)
        if account.status == Linked.DISABLED:
            # Reactivado: su contraseña pudo cambiar mientras tanto.
            account.status = Linked.NEEDS_PASSWORD

    # ── Utilidades ────────────────────────────────────────────────────────

    def _guard(self, what: str, fn, *args, **kwargs):
        """Ejecuta un paso; un fallo de IsardVDI concreto no detiene el resto."""
        try:
            return fn(*args, **kwargs)
        except GLOBAL_FAILURES:
            self.db.rollback()
            raise
        except IsardError as exc:
            self.db.rollback()
            logger.warning("IsardVDI: no se pudo sincronizar %s: %s", what, _short(exc))
            return None


def sync_directory(
    db: Session, client: IsardClient, settings: IsardSettings, now: datetime, *, full: bool
) -> None:
    Directory(db, client, settings, now).run(full=full)


def directory_needs_attention(
    db: Session, client: IsardClient, settings: IsardSettings, now: datetime
) -> bool:
    return Directory(db, client, settings, now).needs_attention()
