from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Gateway(Base):
    """Gateway: la puerta entre una maqueta física y la aplicación (hoy, un MikroTik).

    El gateway no expone nada: es él quien llama a ReMaKET por HTTPS (alta y
    heartbeats). Se autentica con un secreto propio que recibe en el alta,
    canjeando un código de un solo uso; de ambos solo se guarda el SHA-256.

    Los datos del último heartbeat se guardan tal cual; el estado (en línea,
    desconectado, túnel activo…) se calcula al leerlos.
    """

    __tablename__ = "gateways"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    # La administración asigna el gateway a un centro; el profesorado del centro
    # decide a qué maqueta. Si se borra el centro, el gateway queda sin asignar.
    training_center_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("training_centers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Una maqueta (del mismo centro) tiene como mucho un gateway; al borrar la
    # maqueta, el gateway queda libre para otra.
    mockup_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("mockups.id", ondelete="SET NULL"), nullable=True, unique=True
    )

    # Alta: código de un solo uso (hash) y su caducidad.
    enrollment_token_hash: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    enrollment_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Secreto con el que se autentica el gateway (hash); nulo hasta el alta.
    secret_hash: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    enrolled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Último heartbeat
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    serial: Mapped[str | None] = mapped_column(String, nullable=True)
    model: Mapped[str | None] = mapped_column(String, nullable=True)
    routeros_version: Mapped[str | None] = mapped_column(String, nullable=True)
    agent_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wan_address: Mapped[str | None] = mapped_column(String, nullable=True)
    uptime_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cpu_load: Mapped[int | None] = mapped_column(Integer, nullable=True)
    free_memory: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Número de peers WireGuard y su handshake más reciente (nulo si nunca).
    tunnel_peers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tunnel_handshake_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── IsardVDI ──────────────────────────────────────────────────────────
    # Subred publicada: la que IsardVDI enruta hacia el gateway (Remote VPN).
    # Se asigna al crear el gateway y no cambia nunca.
    published_subnet: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    # Grupo de IsardVDI del gateway y usuario de IsardVDI (el de la maqueta)
    # que el worker ha dejado en él como grupo secundario. Los escribe el worker.
    isard_group_id: Mapped[str | None] = mapped_column(String, nullable=True)
    isard_member_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # Remote VPN que crea a mano un admin de IsardVDI: su .conf, cifrado con
    # GATEWAY_SECRETS_KEY (lleva la clave privada WireGuard), y datos no secretos.
    vpn_conf_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    vpn_address: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    vpn_endpoint: Mapped[str | None] = mapped_column(String, nullable=True)
    vpn_configured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Interfaz LAN del gateway (hacia la maqueta); depende del equipo. La red
    # local (subred, IP, DHCP) es de la maqueta asignada (Mockup.lan_*).
    lan_interface: Mapped[str] = mapped_column(
        String, nullable=False, default="bridge", server_default="bridge"
    )

    # ── Configuración aplicada ────────────────────────────────────────────
    # Versión (hash) de la configuración que el gateway confirma tener
    # aplicada, y el último fallo al aplicar una versión (tras el que el
    # gateway volvió a la anterior).
    config_applied: Mapped[str | None] = mapped_column(String, nullable=True)
    config_applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    config_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_error_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Contraseña del usuario admin del gateway (custodiada) ─────────────
    # La genera ReMaKET, la aplica la configuración del gateway y solo la
    # administración puede consultarla; cada consulta queda registrada.
    admin_password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    # La anterior, mientras el gateway no confirme que ya tiene la nueva: hasta
    # entonces (sin conexión, fallo y vuelta atrás) puede ser la que funciona.
    admin_password_previous_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_password_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_password_set_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_password_revealed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    admin_password_revealed_by_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    training_center: Mapped["TrainingCenter | None"] = relationship("TrainingCenter")  # noqa: F821
    admin_password_revealed_by: Mapped["User | None"] = relationship("User")  # noqa: F821
    mockup: Mapped["Mockup | None"] = relationship("Mockup", back_populates="gateway")  # noqa: F821
