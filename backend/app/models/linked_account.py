from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import LinkedAccountStatus


class LinkedAccount(Base):
    """Cuenta de un usuario de Remaket en un sistema externo (hoy, IsardVDI).

    Remaket es la fuente de verdad: el worker crea, actualiza y desactiva la
    cuenta externa según el usuario. Si el usuario se borra, la fila queda sin
    ``user_id`` hasta que el worker desactiva la cuenta externa.
    """

    __tablename__ = "linked_accounts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    username: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[LinkedAccountStatus] = mapped_column(
        Enum(LinkedAccountStatus), default=LinkedAccountStatus.NEEDS_PASSWORD, nullable=False
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    user: Mapped["User | None"] = relationship("User")  # noqa: F821

    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_linked_account_user"),)


class PasswordOutbox(Base):
    """Contraseña pendiente de sincronizar, cifrada para el worker (ver ``app.sealing``).

    Una por usuario y proveedor: la más reciente sustituye a la anterior. El
    worker la borra en cuanto la aplica, salvo que mientras tanto haya llegado
    otra: esa se queda para el siguiente ciclo.
    """

    __tablename__ = "password_outbox"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String, nullable=False)
    sealed: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship("User")  # noqa: F821

    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_password_outbox_user"),)
