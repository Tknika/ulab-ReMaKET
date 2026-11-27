from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class IsardCatalogTemplate(Base):
    """Copia local de las plantillas de la categoría de Remaket en IsardVDI.

    La mantiene el worker (el único proceso con credenciales de IsardVDI); la
    API solo la lee. ``owner_id`` es el usuario de IsardVDI propietario: la
    plantilla pertenece al centro del profesor vinculado a ese usuario.
    """

    __tablename__ = "isard_templates"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
