from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import Role


class ImpersonationSession(Base):
    """Una suplantación: quién entró en qué cuenta, con qué alcance y cuándo.

    Se crea al emitir el token (``impersonation_service.start``); su ``id`` va
    en el token como ``jti`` y cada petición que lo usa deja una fila en
    ``impersonation_requests``. ``ended_at`` solo se rellena con «Volver a mi
    sesión», y desde ese momento el token no vale (revocado). Si se cierra la
    pestaña, el token caduca en ``expires_at`` sin registro del fin.

    Guarda el email y el rol de las dos partes tal como eran al empezar, para
    que el historial siga diciendo quién fue aunque después cambien o se
    borre la cuenta (los ids quedan a NULL). Se conserva
    ``IMPERSONATION_RETENTION_DAYS`` días desde ``started_at``
    (``retention-worker``).
    """

    __tablename__ = "impersonation_sessions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    actor_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_email: Mapped[str] = mapped_column(String, nullable=False)
    actor_role: Mapped[Role] = mapped_column(Enum(Role), nullable=False)
    user_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_email: Mapped[str] = mapped_column(String, nullable=False)
    user_role: Mapped[Role] = mapped_column(Enum(Role), nullable=False)
    # Solo lectura (el profesorado) o acceso completo (la administración).
    read_only: Mapped[bool] = mapped_column(Boolean, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    requests: Mapped[list[ImpersonationRequest]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class ImpersonationRequest(Base):
    """Una petición a la API hecha con un token de suplantación.

    También las rechazadas por ser de solo lectura: muestran qué se intentó.
    Solo método y ruta, sin la query ni el cuerpo.
    """

    __tablename__ = "impersonation_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String, ForeignKey("impersonation_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(2048), nullable=False)

    session: Mapped[ImpersonationSession] = relationship(back_populates="requests")
