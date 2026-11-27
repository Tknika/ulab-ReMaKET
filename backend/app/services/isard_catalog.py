"""Catálogo de plantillas de IsardVDI disponibles para las maquetas.

El worker (único proceso con credenciales de IsardVDI) copia periódicamente en
``isard_templates`` las plantillas listas de la categoría de Remaket, con su
propietario. La API solo lee esa tabla.

Una plantilla pertenece al centro del profesor que la creó: su propietario en
IsardVDI es la cuenta vinculada de un profesor de Remaket. No hace falta
compartirla con nadie: el worker, como Manager de la categoría, puede usarla.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.integrations.isard import IsardTemplate
from app.models import IsardCatalogTemplate, LinkedAccount, TrainingCenter, User
from app.models.enums import Role
from app.queries import full_name

PROVIDER = "isard"


@dataclass(frozen=True)
class CenterTemplate:
    id: str
    name: str
    description: str | None
    owner: str


def _for_center(db: Session, center: TrainingCenter | None):
    if center is None:
        return []
    return (
        db.query(IsardCatalogTemplate, User)
        .join(LinkedAccount, LinkedAccount.external_id == IsardCatalogTemplate.owner_id)
        .join(User, User.id == LinkedAccount.user_id)
        .filter(
            LinkedAccount.provider == PROVIDER,
            User.training_center_id == center.id,
            User.role == Role.TEACHER,
        )
        .all()
    )


def list_for_center(
    db: Session, center: TrainingCenter | None, search: str | None = None
) -> list[CenterTemplate]:
    templates = [
        CenterTemplate(id=t.id, name=t.name, description=t.description, owner=full_name(u))
        for t, u in _for_center(db, center)
    ]
    query = (search or "").strip().casefold()
    if query:
        templates = [
            t
            for t in templates
            if any(query in (value or "").casefold() for value in (t.name, t.description, t.owner))
        ]
    return sorted(templates, key=lambda t: t.name.casefold())


def find_for_center(
    db: Session, center: TrainingCenter | None, template_id: str
) -> IsardCatalogTemplate | None:
    return next((t for t, _ in _for_center(db, center) if t.id == template_id), None)


# ── Sincronización (worker) ───────────────────────────────────────────────────


def _usable(template: IsardTemplate) -> bool:
    return template.status in (None, "Stopped")


def sync(db: Session, templates: Iterable[IsardTemplate], *, now: datetime) -> int:
    """Sustituye el catálogo local por el de IsardVDI. Devuelve cuántas quedan."""
    usable = {t.id: t for t in templates if _usable(t)}
    stored = {t.id: t for t in db.query(IsardCatalogTemplate).all()}

    for template_id, row in stored.items():
        if template_id not in usable:
            db.delete(row)
    for template_id, t in usable.items():
        row = stored.get(template_id) or IsardCatalogTemplate(id=template_id)
        row.name = t.name
        row.description = t.description
        row.owner_id = t.owner_id
        row.synced_at = now
        db.add(row)
    db.commit()
    return len(usable)
