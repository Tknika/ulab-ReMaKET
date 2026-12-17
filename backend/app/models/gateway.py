from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, false, func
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

    # Heartbeat: cada cuánto lo envía (nulo: el valor global), el último intervalo
    # que se le ha enviado y lo que puede tardar el siguiente. Al cambiar el intervalo,
    # el siguiente puede llegar con el anterior: se espera el mayor de los dos.
    heartbeat_interval: Mapped[int | None] = mapped_column(Integer, nullable=True)
    heartbeat_interval_sent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    heartbeat_expected_gap: Mapped[int | None] = mapped_column(Integer, nullable=True)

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
    # Diagnóstico del túnel (agente v2): si el gateway resuelve el nombre del
    # endpoint de IsardVDI (nulo si no informa), a qué IP y si esa IP le responde
    # al ping. Y la última vez que el túnel funcionó con esta Remote VPN (su
    # último handshake) y la IP de la red del centro que tenía entonces.
    tunnel_dns_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    tunnel_endpoint_ip: Mapped[str | None] = mapped_column(String, nullable=True)
    tunnel_ping_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    tunnel_last_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    tunnel_last_up_wan: Mapped[str | None] = mapped_column(String, nullable=True)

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

    # ── Avisos por correo (los gestiona gateway-monitor-worker) ───────────
    # Desde cuándo hay una incidencia avisada (sin conexión, túnel caído); al
    # recuperarse se avisa y se borra. Y la última versión fallida avisada.
    alert_offline_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    alert_tunnel_down_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    alert_config_error: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    # ── Acciones remotas (reiniciar, reintentar la configuración, pedir el registro) ──
    # ReMaKET no entra en el gateway: la acción espera aquí y viaja en la
    # respuesta del siguiente heartbeat, que la entrega una sola vez.
    pending_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    pending_action_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    pending_action_by_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    last_action: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_action_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Últimas líneas del registro del gateway, tal como las envió (sin secretos).
    log_lines: Mapped[list | None] = mapped_column(JSON, nullable=True)
    log_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Copias de la configuración (ver GatewayBackup) ─────────────────────
    # Última vez que el gateway envió su /export (haya cambiado o no) y última
    # vez que ReMaKET se lo pidió (para no pedirlo en cada heartbeat si falla).
    backup_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    backup_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now(), nullable=True
    )

    training_center: Mapped[TrainingCenter | None] = relationship("TrainingCenter")  # noqa: F821
    admin_password_revealed_by: Mapped[User | None] = relationship(  # noqa: F821
        "User", foreign_keys=[admin_password_revealed_by_id]
    )
    pending_action_by: Mapped[User | None] = relationship(  # noqa: F821
        "User", foreign_keys=[pending_action_by_id]
    )
    mockup: Mapped[Mockup | None] = relationship("Mockup", back_populates="gateway")  # noqa: F821
    backups: Mapped[list[GatewayBackup]] = relationship(
        "GatewayBackup",
        back_populates="gateway",
        cascade="all, delete-orphan",
        order_by="GatewayBackup.created_at.desc()",
    )


class GatewayBackup(Base):
    """Copia de la configuración de un gateway (su ``/export``).

    Solo se guarda una copia nueva cuando la configuración cambia. Se guarda
    sin los scripts de ReMaKET (el agente y su secreto). RouterOS no exporta
    las contraseñas ni las claves privadas. Si cambió sin que ReMaKET aplicara
    una configuración, es un cambio manual y se avisa a la administración.
    """

    __tablename__ = "gateway_backups"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid4()))
    gateway_id: Mapped[str] = mapped_column(
        String, ForeignKey("gateways.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    routeros_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # SHA-256 de la configuración sin comentarios (la cabecera lleva la fecha).
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    # Diferido: los listados y el monitor solo necesitan los metadatos.
    content: Mapped[str] = mapped_column(Text, nullable=False, deferred=True)
    manual_change: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )
    # Secciones que cambiaron respecto a la copia anterior (p. ej. "/ip address").
    changed_sections: Mapped[list | None] = mapped_column(JSON, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    gateway: Mapped[Gateway] = relationship("Gateway", back_populates="backups")
    reviewed_by: Mapped[User | None] = relationship("User")  # noqa: F821
