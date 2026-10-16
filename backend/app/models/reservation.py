from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import ReservationStatus


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    slot_id: Mapped[str] = mapped_column(
        String, ForeignKey("availability_slots.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus), default=ReservationStatus.CONFIRMED, nullable=False
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    mockup: Mapped["Mockup"] = relationship("Mockup", back_populates="reservations")  # noqa: F821
    slot: Mapped["AvailabilitySlot"] = relationship(  # noqa: F821
        "AvailabilitySlot", back_populates="reservations"
    )
    student: Mapped["User"] = relationship("User", back_populates="reservations")  # noqa: F821

    __table_args__ = (
        UniqueConstraint("slot_id", "student_id", name="uq_slot_student"),
    )
