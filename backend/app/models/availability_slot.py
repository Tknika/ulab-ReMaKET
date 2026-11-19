from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

#: Centros a los que se restringe la reserva de un hueco.
#: Sin filas para un hueco, la reserva queda abierta a cualquier centro.
slot_allowed_centers = Table(
    "slot_allowed_centers",
    Base.metadata,
    Column(
        "slot_id",
        String,
        ForeignKey("availability_slots.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "training_center_id",
        String,
        ForeignKey("training_centers.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    # Creado en la migración 010: acelera el filtro inverso por centro.
    Index("ix_slot_allowed_centers_training_center_id", "training_center_id"),
)


class AvailabilitySlot(Base):
    __tablename__ = "availability_slots"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int] = mapped_column(
        Integer, default=1, server_default=text("1"), nullable=False
    )
    recurrence_group: Mapped[str | None] = mapped_column(String, nullable=True)
    is_cancelled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    mockup: Mapped["Mockup"] = relationship("Mockup", back_populates="availability_slots")  # noqa: F821
    reservations: Mapped[list["Reservation"]] = relationship(  # noqa: F821
        "Reservation", back_populates="slot"
    )
    allowed_centers: Mapped[list["TrainingCenter"]] = relationship(  # noqa: F821
        "TrainingCenter",
        secondary=slot_allowed_centers,
        lazy="selectin",
    )

    __table_args__ = (
        Index("ix_slots_mockup_dates", "mockup_id", "starts_at", "ends_at"),
        CheckConstraint("ends_at > starts_at", name="ck_availability_slots_ends_after_starts"),
        CheckConstraint("capacity >= 1", name="ck_availability_slots_capacity_positive"),
    )
