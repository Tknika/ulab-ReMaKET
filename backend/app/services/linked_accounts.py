"""Cuentas vinculadas: la cuenta de cada usuario de Remaket en IsardVDI.

La API no habla con IsardVDI. Su papel es:

- encolar la contraseña del usuario, **cifrada para el worker**, en los únicos
  momentos en que la ve en claro: alta, cambio, restablecimiento, primer login
  sin cuenta vinculada y el botón «Sincronizar» del perfil;
- mostrar el estado de la cuenta en el perfil.

El worker crea o actualiza la cuenta en IsardVDI con esa contraseña, de modo
que el usuario entra en IsardVDI con la misma que en Remaket.

Tienen cuenta el profesorado con centro (rol ``advanced``) y los
administradores (``manager``). El alumnado no: entra por el enlace directo de
su máquina.
"""

import logging
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import events
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.integrations.isard import get_isard_settings
from app.models import LinkedAccount, PasswordOutbox, User
from app.models.enums import LinkedAccountStatus, Role
from app.schemas.linked_account import LinkedAccountResponse, LinkedAccountSummary
from app.sealing import SealingError, seal
from app.services.auth_service import verify_password

logger = logging.getLogger(__name__)

PROVIDER = "isard"


def eligible(user: User | None) -> bool:
    """¿Debe tener este usuario cuenta en IsardVDI?"""
    if user is None or not user.is_active:
        return False
    return user.role == Role.ADMIN or (
        user.role == Role.TEACHER and user.training_center_id is not None
    )


def _enabled() -> bool:
    return bool(get_isard_settings().password_public_key)


def _account(db: Session, user: User) -> LinkedAccount | None:
    return (
        db.query(LinkedAccount)
        .filter(LinkedAccount.user_id == user.id, LinkedAccount.provider == PROVIDER)
        .first()
    )


def ensure_account(db: Session, user_id: str) -> LinkedAccount:
    """Cuenta vinculada del usuario, creándola si aún no existe.

    La crean la API (al encolar una contraseña) y el worker (al repasar las
    cuentas), cada uno en su transacción. Con ``ON CONFLICT DO NOTHING``, si
    los dos la crean a la vez, el segundo espera al primero y usa su cuenta en
    vez de fallar por la restricción única.
    """
    db.execute(
        insert(LinkedAccount)
        .values(
            id=str(uuid4()),
            user_id=user_id,
            provider=PROVIDER,
            status=LinkedAccountStatus.NEEDS_PASSWORD,
        )
        .on_conflict_do_nothing(constraint="uq_linked_account_user")
    )
    return (
        db.query(LinkedAccount)
        .filter(LinkedAccount.user_id == user_id, LinkedAccount.provider == PROVIDER)
        .one()
    )


def queue_password(db: Session, user: User, password: str) -> bool:
    """Encola la contraseña para el worker. Devuelve False si no aplica.

    Nunca rompe el flujo que la llama (alta, login…): si falla, lo registra y
    la cuenta queda pendiente de sincronizar.
    """
    if not (_enabled() and eligible(user)):
        return False
    try:
        sealed = seal(get_isard_settings().password_public_key, password)
    except SealingError:
        logger.exception("No se pudo cifrar la contraseña: revisa ISARD_PASSWORD_PUBLIC_KEY")
        return False
    # Primero la cuenta y después la cola, en el mismo orden que el worker
    # (``isard_directory.Directory.apply_passwords``), para no bloquearse mutuamente.
    ensure_account(db, user.id)
    # Una fila por usuario: la contraseña nueva sustituye a la pendiente. Con
    # el upsert, dos peticiones a la vez del mismo usuario no chocan con
    # ``uq_password_outbox_user``: la segunda espera y deja la suya.
    stmt = insert(PasswordOutbox).values(
        id=str(uuid4()), user_id=user.id, provider=PROVIDER, sealed=sealed, attempts=0
    )
    db.execute(
        stmt.on_conflict_do_update(
            constraint="uq_password_outbox_user",
            set_={
                "sealed": stmt.excluded.sealed,
                "attempts": 0,
                "last_error": None,
                "next_attempt_at": None,
            },
        )
    )
    # El upsert no pasa por el ORM: se avisa a mano (el perfil pasa a «sincronizando»).
    events.touch(db, PasswordOutbox, "linked_account.changed", user_id=user.id, provider=PROVIDER)
    db.commit()
    return True


def on_login(db: Session, user: User, password: str) -> None:
    """Vincula en el login a quien aún no tiene la cuenta sincronizada."""
    if not (_enabled() and eligible(user)):
        return
    account = _account(db, user)
    if account is not None and account.status == LinkedAccountStatus.LINKED:
        return
    queue_password(db, user, password)


def list_for_user(db: Session, user: User) -> list[LinkedAccountResponse]:
    if not (_enabled() and eligible(user)):
        return []
    account = _account(db, user)
    syncing = (
        db.query(PasswordOutbox)
        .filter(PasswordOutbox.user_id == user.id, PasswordOutbox.provider == PROVIDER)
        .first()
        is not None
    )
    return [
        LinkedAccountResponse(
            provider=PROVIDER,
            status=account.status if account else LinkedAccountStatus.NEEDS_PASSWORD,
            username=(account.username if account and account.username else user.email),
            login_url=get_isard_settings().login_url or None,
            syncing=syncing,
            last_synced_at=account.last_synced_at if account else None,
        )
    ]


def summaries(db: Session, users: list[User]) -> dict[str, list[LinkedAccountSummary]]:
    """Estado de la cuenta de cada usuario, para la lista de la administración.

    Quien tiene fila la muestra tal cual (también ``DISABLED`` al desactivarlo);
    quien debe tener cuenta y aún no tiene fila, ``NEEDS_PASSWORD``, como en
    su perfil. Dos consultas para toda la lista.
    """
    if not (users and _enabled()):
        return {}
    ids = [u.id for u in users]
    accounts = {
        a.user_id: a
        for a in db.query(LinkedAccount).filter(
            LinkedAccount.user_id.in_(ids), LinkedAccount.provider == PROVIDER
        )
    }
    queued = {
        user_id
        for (user_id,) in db.query(PasswordOutbox.user_id).filter(
            PasswordOutbox.user_id.in_(ids), PasswordOutbox.provider == PROVIDER
        )
    }
    result: dict[str, list[LinkedAccountSummary]] = {}
    for u in users:
        account = accounts.get(u.id)
        if account is None and not eligible(u):
            continue
        result[u.id] = [
            LinkedAccountSummary(
                provider=PROVIDER,
                status=account.status if account else LinkedAccountStatus.NEEDS_PASSWORD,
                syncing=u.id in queued,
                last_error=account.last_error if account and account.status == LinkedAccountStatus.ERROR else None,
            )
        ]
    return result


def sync_with_password(db: Session, user: User, provider: str, password: str) -> None:
    """Botón «Sincronizar»: la contraseña tiene que ser la de Remaket."""
    if provider != PROVIDER or not _enabled():
        raise NotFoundError("Cuenta vinculada no disponible")
    if not eligible(user):
        raise ConflictError("Tu usuario no tiene cuenta en IsardVDI")
    if not verify_password(password, user.password_hash):
        raise ValidationError("La contraseña no coincide con la de Remaket")
    queue_password(db, user, password)
