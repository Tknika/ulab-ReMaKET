from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import Language, MaterialType, ResourceKind


class MockupTranslation(Base):
    __tablename__ = "mockup_translations"
    __table_args__ = (UniqueConstraint("mockup_id", "language", name="uq_mockup_language"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[Language] = mapped_column(Enum(Language), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    short_description: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    mockup: Mapped[Mockup] = relationship("Mockup", back_populates="translations")


class Mockup(Base):
    __tablename__ = "mockups"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String, nullable=False)
    slug: Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)
    # Plantilla de IsardVDI a partir de la que se crea el deployment de cada reserva.
    # El nombre es una copia para mostrarlo sin consultar IsardVDI.
    isard_template_id: Mapped[str | None] = mapped_column(String, nullable=True)
    isard_template_name: Mapped[str | None] = mapped_column(String, nullable=True)
    # Usuario de IsardVDI de la maqueta (lo crea el worker): las máquinas de sus
    # reservas son suyas, para aislar la red de cada maqueta física.
    isard_user_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # Red local de la maqueta física (la de sus equipos), que aplica su gateway.
    # Por defecto, la de fábrica de MikroTik. El gateway la traduce 1:1 a su
    # subred publicada, que es la que ven las máquinas de IsardVDI.
    lan_subnet: Mapped[str] = mapped_column(
        String, nullable=False, default="192.168.88.0/24", server_default="192.168.88.0/24"
    )
    lan_router_ip: Mapped[str] = mapped_column(
        String, nullable=False, default="192.168.88.1", server_default="192.168.88.1"
    )
    lan_dhcp_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    lan_dhcp_start: Mapped[str] = mapped_column(
        String, nullable=False, default="192.168.88.100", server_default="192.168.88.100"
    )
    lan_dhcp_end: Mapped[str] = mapped_column(
        String, nullable=False, default="192.168.88.199", server_default="192.168.88.199"
    )
    is_published: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    training_center_id: Mapped[str] = mapped_column(
        String, ForeignKey("training_centers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_id: Mapped[str] = mapped_column(
        String, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    __table_args__ = (
        # Acelera el listado público, que solo filtra por is_published = true
        Index("ix_mockups_is_published", "is_published", postgresql_where=text("is_published = true")),
    )

    training_center: Mapped[TrainingCenter] = relationship(  # noqa: F821
        "TrainingCenter", back_populates="mockups"
    )
    created_by: Mapped[User] = relationship(  # noqa: F821
        "User", back_populates="created_mockups"
    )
    translations: Mapped[list[MockupTranslation]] = relationship(
        "MockupTranslation", back_populates="mockup", cascade="all, delete-orphan"
    )
    images: Mapped[list[MockupImage]] = relationship(
        "MockupImage", back_populates="mockup", cascade="all, delete-orphan"
    )
    resources: Mapped[list[MockupResource]] = relationship(
        "MockupResource",
        back_populates="mockup",
        cascade="all, delete-orphan",
        order_by="MockupResource.position",
    )
    availability_slots: Mapped[list[AvailabilitySlot]] = relationship(  # noqa: F821
        "AvailabilitySlot", back_populates="mockup", cascade="all, delete-orphan"
    )
    reservations: Mapped[list[Reservation]] = relationship(  # noqa: F821
        "Reservation", back_populates="mockup"
    )
    devices: Mapped[list[MockupDevice]] = relationship(
        "MockupDevice",
        back_populates="mockup",
        cascade="all, delete-orphan",
        order_by="MockupDevice.position",
    )
    # Gateway que conecta la maqueta con IsardVDI (si lo tiene).
    gateway: Mapped[Gateway | None] = relationship(  # noqa: F821
        "Gateway", back_populates="mockup", uselist=False
    )

    # ── Vistas por tipo sobre la tabla unificada de recursos ────────────────
    # Mantienen el contrato del API (materials/practices/examples/
    # teaching_resources) sin duplicar tablas ni columnas.

    @property
    def materials(self) -> list[MockupResource]:
        return [r for r in self.resources if r.kind is ResourceKind.MATERIAL]

    @property
    def practices(self) -> list[MockupResource]:
        return [r for r in self.resources if r.kind is ResourceKind.PRACTICE]

    @property
    def examples(self) -> list[MockupResource]:
        return [r for r in self.resources if r.kind is ResourceKind.EXAMPLE]

    @property
    def teaching_resources(self) -> list[MockupResource]:
        return [r for r in self.resources if r.kind is ResourceKind.TEACHING_RESOURCE]


class MockupImage(Base):
    __tablename__ = "mockup_images"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url: Mapped[str] = mapped_column(String, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String, nullable=True)
    position: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )

    mockup: Mapped[Mockup] = relationship("Mockup", back_populates="images")

    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_mockup_images_position_non_negative"),
    )


class MockupResource(Base):
    """Recurso de una maqueta (material, práctica, ejemplo o recurso docente).

    Las cuatro categorías comparten estructura, así que viven en una única
    tabla discriminada por `kind`. Añadir una nueva categoría solo requiere
    un valor más en `ResourceKind`, sin tablas ni migraciones adicionales.
    """

    __tablename__ = "mockup_resources"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[ResourceKind] = mapped_column(Enum(ResourceKind), nullable=False)
    position: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    mockup: Mapped[Mockup] = relationship("Mockup", back_populates="resources")
    translations: Mapped[list[MockupResourceTranslation]] = relationship(
        "MockupResourceTranslation",
        back_populates="resource",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_mockup_resources_mockup_kind", "mockup_id", "kind", "position"),
        CheckConstraint("position >= 0", name="ck_mockup_resources_position_non_negative"),
    )


class MockupResourceTranslation(Base):
    """Traducción de un recurso.

    `resource_type`/`url` se usan en materiales (PDF/URL/VIDEO); `pdf_url` en
    prácticas, ejemplos y recursos docentes. El CHECK impide rellenar ambos.
    """

    __tablename__ = "mockup_resource_translations"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    resource_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockup_resources.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[Language] = mapped_column(Enum(Language), nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_type: Mapped[MaterialType | None] = mapped_column(
        Enum(MaterialType), nullable=True
    )
    url: Mapped[str | None] = mapped_column(String, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(String, nullable=True)

    resource: Mapped[MockupResource] = relationship(
        "MockupResource", back_populates="translations"
    )

    __table_args__ = (
        UniqueConstraint("resource_id", "language", name="uq_resource_language"),
        CheckConstraint(
            "NOT (url IS NOT NULL AND pdf_url IS NOT NULL)",
            name="ck_mockup_resource_translations_single_location",
        ),
    )


class MockupDevice(Base):
    """Equipo de la maqueta con IP fija (PLC, cámara…) en su red local.

    Sirve para mostrar a profesorado y alumnado cómo se llega a cada equipo
    desde las máquinas de IsardVDI (su IP en la subred publicada).
    """

    __tablename__ = "mockup_devices"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    mockup_id: Mapped[str] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    ip: Mapped[str] = mapped_column(String, nullable=False)
    position: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    # Última comprobación del gateway (ping): ¿responde? y cuándo se comprobó.
    reachable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    mockup: Mapped[Mockup] = relationship("Mockup", back_populates="devices")

    __table_args__ = (
        UniqueConstraint("mockup_id", "ip", name="uq_mockup_device_ip"),
        CheckConstraint("position >= 0", name="ck_mockup_devices_position_non_negative"),
    )
