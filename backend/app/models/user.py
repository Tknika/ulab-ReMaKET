from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import Language, Role


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    first_name: Mapped[str] = mapped_column(String, nullable=False)
    last_name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[Role] = mapped_column(Enum(Role), nullable=False)
    locale: Mapped[Language] = mapped_column(Enum(Language), default=Language.ES, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    password_reset_token_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    password_reset_token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    training_center_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("training_centers.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    __table_args__ = (
        # Solo indexa los tokens de reset activos (la mayoría de filas tienen NULL)
        Index(
            "ix_users_password_reset_token_hash",
            "password_reset_token_hash",
            postgresql_where=text("password_reset_token_hash IS NOT NULL"),
        ),
    )

    training_center: Mapped["TrainingCenter | None"] = relationship(  # noqa: F821
        "TrainingCenter", back_populates="users"
    )
    created_mockups: Mapped[list["Mockup"]] = relationship(  # noqa: F821
        "Mockup", back_populates="created_by"
    )
    reservations: Mapped[list["Reservation"]] = relationship(  # noqa: F821
        "Reservation", back_populates="student"
    )
