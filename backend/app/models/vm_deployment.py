from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import DeploymentStatus


class VmDeployment(Base):
    """Máquina virtual de IsardVDI asociada a una reserva (una por reserva).

    Las fechas de creación y limpieza no se almacenan: el worker las deriva de
    la franja de la reserva, de modo que siguen siendo correctas si cambian
    las reservas vecinas.
    """

    __tablename__ = "vm_deployments"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    reservation_id: Mapped[str] = mapped_column(
        String,
        # RESTRICT: borrar una reserva con máquina dejaría la VM huérfana en IsardVDI.
        ForeignKey("reservations.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    status: Mapped[DeploymentStatus] = mapped_column(
        Enum(DeploymentStatus), default=DeploymentStatus.PENDING, nullable=False
    )
    isard_deployment_id: Mapped[str | None] = mapped_column(String, nullable=True)

    attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    notify_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    provisioning_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    provisioned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Enlace de acceso a la máquina, solo mientras el alumno tiene acceso: lo
    # muestra ReMaKET en «Mis reservas». Se borra al cortar el acceso, y a
    # partir de ahí tampoco funcionaría (la máquina se oculta y se elimina).
    access_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    access_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cleaned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Cuándo se avisó del fallo (máquina no preparada o correo no entregado).
    failure_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    reservation: Mapped["Reservation"] = relationship("Reservation")  # noqa: F821

    __table_args__ = (Index("ix_vm_deployments_status_next", "status", "next_attempt_at"),)
