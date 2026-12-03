import re
from collections import Counter
from datetime import datetime
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models import (
    AvailabilitySlot,
    Gateway,
    Mockup,
    MockupImage,
    MockupResource,
    MockupResourceTranslation,
    MockupTranslation,
    Reservation,
    TrainingCenter,
    User,
)
from app.models.enums import ResourceKind
from app.policies import ensure_same_center, get_or_404
from app.queries import (
    MOCKUP_EAGER_DETAIL,
    MOCKUP_EAGER_LIST,
    MOCKUP_EAGER_TEACHING,
    active_reservations_count_by_slot,
    first_image_url,
    reservations_count_by_mockup,
    slots_count_by_mockup,
)
from app.schemas.mockup import (
    AdminMockupSummary,
    AdminStatisticsResponse,
    ReservationByCenterRow,
    ReservationByMockupRow,
    ManagedMockupDetail,
    ManagedMockupInput,
    ManagedMockupSummary,
    ManagedAvailabilitySlotResponse,
    MockupDeviceResponse,
    MockupNetworkResponse,
    PublicAvailabilitySlotResponse,
    PublicMockupDetail,
    PublicMockupListItem,
)
from app.models.enums import Language, ReservationStatus
from app.services import gateway_service, isard_catalog, mockup_network


def _pick_canonical_name(translations) -> str:
    """Return the ES name (or first available) for use as canonical slug-source and admin display."""
    for t in translations:
        if t.language == Language.ES:
            return t.name
    return translations[0].name if translations else "maqueta"


def _slugify(text: str) -> str:
    slug = text.lower().strip()
    slug = re.sub(r"[àáâãäå]", "a", slug)
    slug = re.sub(r"[èéêë]", "e", slug)
    slug = re.sub(r"[ìíîï]", "i", slug)
    slug = re.sub(r"[òóôõö]", "o", slug)
    slug = re.sub(r"[ùúûü]", "u", slug)
    slug = re.sub(r"[ñ]", "n", slug)
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def _unique_slug(db: Session, base: str) -> str:
    slug = _slugify(base)
    candidate = slug
    counter = 1
    while db.query(Mockup).filter(Mockup.slug == candidate).first():
        candidate = f"{slug}-{counter}"
        counter += 1
    return candidate


def list_public_mockups(db: Session) -> list[PublicMockupListItem]:
    mockups = (
        db.query(Mockup)
        .filter(Mockup.is_published == True)  # noqa: E712
        .options(*MOCKUP_EAGER_LIST)
        .all()
    )
    result = []
    for m in mockups:
        result.append(
            PublicMockupListItem(
                id=m.id,
                slug=m.slug,
                translations=m.translations,
                training_center_name=m.training_center.name,
                image_url=first_image_url(m.images),
            )
        )
    return result


def get_public_mockup_by_slug(db: Session, slug: str) -> PublicMockupDetail:
    m = (
        db.query(Mockup)
        .filter(Mockup.slug == slug, Mockup.is_published == True)  # noqa: E712
        .options(*MOCKUP_EAGER_DETAIL)
        .first()
    )
    if m is None:
        raise NotFoundError("Maqueta no encontrada")

    counts = active_reservations_count_by_slot(
        db, [s.id for s in m.availability_slots]
    )
    slots = []
    for s in m.availability_slots:
        if not s.is_cancelled:
            slots.append(
                PublicAvailabilitySlotResponse(
                    id=s.id,
                    starts_at=s.starts_at,
                    ends_at=s.ends_at,
                    capacity=s.capacity,
                    is_cancelled=s.is_cancelled,
                    reservations_count=counts.get(s.id, 0),
                    allowed_centers=s.allowed_centers,
                )
            )

    return PublicMockupDetail(
        id=m.id,
        slug=m.slug,
        translations=m.translations,
        training_center_name=m.training_center.name,
        images=m.images,
        materials=m.materials,
        practices=m.practices,
        examples=m.examples,
        availability_slots=slots,
    )


def get_teaching_resources_for_slug(db: Session, slug: str) -> list:
    """Return the teaching_resources of a published mockup (teacher-only view)."""
    m = (
        db.query(Mockup)
        .filter(Mockup.slug == slug, Mockup.is_published == True)  # noqa: E712
        .options(*MOCKUP_EAGER_TEACHING)
        .first()
    )
    if m is None:
        raise NotFoundError("Maqueta no encontrada")
    return m.teaching_resources


def list_managed_mockups(db: Session, teacher: User) -> list[ManagedMockupSummary]:
    mockups = (
        db.query(Mockup)
        .filter(Mockup.training_center_id == teacher.training_center_id)
        .options(*MOCKUP_EAGER_LIST, selectinload(Mockup.gateway), selectinload(Mockup.devices))
        .all()
    )
    counts = reservations_count_by_mockup(db, [m.id for m in mockups])
    return [
        ManagedMockupSummary(
            id=m.id,
            slug=m.slug,
            translations=m.translations,
            is_published=m.is_published,
            training_center_name=m.training_center.name,
            image_url=first_image_url(m.images),
            reservations_count=counts.get(m.id, 0),
            created_at=m.created_at,
            gateway=gateway_service.status_for_mockup(m),
        )
        for m in mockups
    ]


def _get_managed_or_403(db: Session, mockup_id: str, teacher: User) -> Mockup:
    """Carga una maqueta con detalle completo validando pertenencia al centro."""
    mockup = (
        db.query(Mockup)
        .filter(Mockup.id == mockup_id)
        .options(*MOCKUP_EAGER_DETAIL)
        .first()
    )
    if mockup is None:
        raise NotFoundError("Maqueta no encontrada")
    ensure_same_center(teacher, mockup)
    return mockup


def get_managed_mockup(db: Session, mockup_id: str, teacher: User) -> ManagedMockupDetail:
    mockup = _get_managed_or_403(db, mockup_id, teacher)
    return _build_managed_detail(db, mockup)


def _build_managed_detail(db: Session, m: Mockup) -> ManagedMockupDetail:
    counts = active_reservations_count_by_slot(
        db, [s.id for s in m.availability_slots]
    )
    slots = [
        ManagedAvailabilitySlotResponse(
            id=s.id,
            starts_at=s.starts_at,
            ends_at=s.ends_at,
            capacity=s.capacity,
            recurrence_group=s.recurrence_group,
            is_cancelled=s.is_cancelled,
            cancellation_reason=s.cancellation_reason,
            reservations_count=counts.get(s.id, 0),
            allowed_centers=s.allowed_centers,
        )
        for s in m.availability_slots
    ]
    return ManagedMockupDetail(
        id=m.id,
        slug=m.slug,
        translations=m.translations,
        isard_template_id=m.isard_template_id,
        isard_template_name=m.isard_template_name,
        is_published=m.is_published,
        training_center_id=m.training_center_id,
        training_center_name=m.training_center.name,
        images=m.images,
        materials=m.materials,
        practices=m.practices,
        examples=m.examples,
        teaching_resources=m.teaching_resources,
        availability_slots=slots,
        created_at=m.created_at,
        gateway=gateway_service.status_for_mockup(m),
        network=_network_response(m),
    )


def _network_response(m: Mockup) -> MockupNetworkResponse:
    net = mockup_network.of_mockup(m)
    published = m.gateway.published_subnet if m.gateway is not None else None
    return MockupNetworkResponse(
        subnet=net.subnet,
        router_ip=net.router_ip,
        dhcp_enabled=net.dhcp_enabled,
        dhcp_start=net.dhcp_start,
        dhcp_end=net.dhcp_end,
        devices=[
            MockupDeviceResponse(
                name=d.name,
                ip=d.ip,
                published_ip=mockup_network.published_ip(d.ip, net.subnet, published),
                reachable=gateway_service.device_reachable(d, m.gateway),
            )
            for d in m.devices
        ],
        published_subnet=published,
    )


def _network(dto: ManagedMockupInput) -> mockup_network.Network:
    return mockup_network.Network(
        subnet=dto.network.subnet,
        router_ip=dto.network.router_ip,
        dhcp_enabled=dto.network.dhcp_enabled,
        dhcp_start=dto.network.dhcp_start,
        dhcp_end=dto.network.dhcp_end,
        devices=tuple(mockup_network.Device(d.name, d.ip) for d in dto.network.devices),
    )


def _check_network(db: Session, dto: ManagedMockupInput, mockup: Mockup | None) -> None:
    """Antes de tocar nada: la red es válida y, si cambia lo que aplica el gateway
    actual de la maqueta, no hay una reserva en curso."""
    chosen = db.get(Gateway, dto.gateway_id) if dto.gateway_id else None
    net = _network(dto)
    mockup_network.validate(net, chosen)
    current = gateway_service.gateway_of_mockup(db, mockup) if mockup is not None else None
    if current is not None and mockup_network.changes_gateway_config(mockup_network.of_mockup(mockup), net):
        gateway_service.ensure_not_in_use(db, mockup.id)


def _apply_network(db: Session, mockup: Mockup, dto: ManagedMockupInput) -> None:
    db.flush()
    mockup_network.apply(db, mockup, _network(dto), gateway_service.gateway_of_mockup(db, mockup))


def _sync_children(db: Session, mockup: Mockup, dto: ManagedMockupInput) -> None:
    """Reemplaza las colecciones hijas de una maqueta (traducciones, imágenes y recursos).

    Se usa tanto en la creación (las colecciones están vacías) como en la
    actualización (se borran y recrean).
    """
    for mt in list(mockup.translations):
        db.delete(mt)
    for img in list(mockup.images):
        db.delete(img)
    for res in list(mockup.resources):
        db.delete(res)
    db.flush()

    for tr in dto.translations:
        db.add(MockupTranslation(id=str(uuid4()), mockup_id=mockup.id, **tr.model_dump()))
    for img in dto.images:
        db.add(MockupImage(id=str(uuid4()), mockup_id=mockup.id, **img.model_dump()))

    # Los cuatro tipos de recurso comparten tabla; `kind` los discrimina.
    resource_specs = (
        (ResourceKind.MATERIAL, dto.materials),
        (ResourceKind.PRACTICE, dto.practices),
        (ResourceKind.EXAMPLE, dto.examples),
        (ResourceKind.TEACHING_RESOURCE, dto.teaching_resources),
    )
    for kind, items in resource_specs:
        for i, item in enumerate(items):
            resource = MockupResource(
                id=str(uuid4()), mockup_id=mockup.id, kind=kind, position=i
            )
            db.add(resource)
            db.flush()
            for t in item.translations:
                fields = t.model_dump()
                # Los materiales usan `type`; la tabla unificada lo llama `resource_type`.
                if "type" in fields:
                    fields["resource_type"] = fields.pop("type")
                db.add(
                    MockupResourceTranslation(
                        id=str(uuid4()),
                        resource_id=resource.id,
                        **fields,
                    )
                )


def _resolve_template(
    db: Session,
    dto: ManagedMockupInput,
    center: TrainingCenter | None,
    current_id: str | None,
    current_name: str | None,
) -> tuple[str | None, str | None]:
    """Valida la plantilla elegida contra el catálogo del centro y obtiene su nombre.

    El catálogo lo mantiene el worker; la API no habla con IsardVDI. Si la
    plantilla no cambia se conserva aunque ya no esté en el catálogo, para que
    editar otros campos de la maqueta no dependa de IsardVDI. El nombre lo fija
    siempre el servidor, nunca el cliente.
    """
    wanted = dto.isard_template_id
    if wanted is None:
        return None, None
    if wanted == current_id:
        return current_id, current_name
    template = isard_catalog.find_for_center(db, center, wanted)
    if template is None:
        raise ValidationError("La plantilla seleccionada no está disponible")
    return template.id, template.name


def create_mockup(
    db: Session,
    dto: ManagedMockupInput,
    teacher: User,
) -> ManagedMockupDetail:
    _check_network(db, dto, None)
    template_id, template_name = _resolve_template(
        db, dto, teacher.training_center, None, None
    )
    canonical_name = _pick_canonical_name(dto.translations) if dto.translations else "maqueta"
    slug = _unique_slug(db, canonical_name)
    mockup = Mockup(
        id=str(uuid4()),
        name=canonical_name,
        slug=slug,
        isard_template_id=template_id,
        isard_template_name=template_name,
        is_published=dto.is_published,
        training_center_id=teacher.training_center_id,
        created_by_id=teacher.id,
    )
    db.add(mockup)
    db.flush()

    _sync_children(db, mockup, dto)
    gateway_service.set_mockup_gateway(db, mockup, dto.gateway_id)
    _apply_network(db, mockup, dto)
    db.commit()
    db.refresh(mockup)
    return _build_managed_detail(db, mockup)


def update_mockup(
    db: Session,
    mockup_id: str,
    dto: ManagedMockupInput,
    teacher: User,
) -> ManagedMockupDetail:
    mockup = _get_managed_or_403(db, mockup_id, teacher)
    _check_network(db, dto, mockup)

    template_id, template_name = _resolve_template(
        db, dto, mockup.training_center, mockup.isard_template_id, mockup.isard_template_name
    )
    mockup.name = _pick_canonical_name(dto.translations) if dto.translations else mockup.name
    mockup.isard_template_id = template_id
    mockup.isard_template_name = template_name
    mockup.is_published = dto.is_published

    _sync_children(db, mockup, dto)
    gateway_service.set_mockup_gateway(db, mockup, dto.gateway_id)
    _apply_network(db, mockup, dto)
    db.commit()
    db.refresh(mockup)
    return _build_managed_detail(db, mockup)


def delete_mockup(db: Session, mockup_id: str, teacher: User) -> None:
    mockup = get_or_404(db, Mockup, mockup_id, "Maqueta no encontrada")
    ensure_same_center(teacher, mockup)
    has_reservations = (
        db.query(Reservation).filter(Reservation.mockup_id == mockup_id).first()
        is not None
    )
    if has_reservations:
        raise ConflictError(
            "No se puede eliminar la maqueta: tiene reservas asociadas"
        )
    db.delete(mockup)
    db.commit()


def list_admin_mockups(db: Session) -> list[AdminMockupSummary]:
    mockups = (
        db.query(Mockup)
        .options(
            *MOCKUP_EAGER_LIST,
            selectinload(Mockup.created_by),
        )
        .all()
    )
    ids = [m.id for m in mockups]
    res_counts = reservations_count_by_mockup(db, ids)
    slot_counts = slots_count_by_mockup(db, ids)
    return [
        AdminMockupSummary(
            id=m.id,
            slug=m.slug,
            name=m.name,
            is_published=m.is_published,
            training_center_name=m.training_center.name,
            teacher_name=f"{m.created_by.first_name} {m.created_by.last_name}",
            reservations_count=res_counts.get(m.id, 0),
            slots_count=slot_counts.get(m.id, 0),
            created_at=m.created_at,
        )
        for m in mockups
    ]


def _parse_date(value: str, label: str) -> datetime:
    """Parsea una fecha ISO, devolviendo un error de dominio legible si es inválida."""
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"Fecha '{label}' no válida: {value}")


def get_admin_statistics(
    db: Session,
    training_center_id: str | None,
    mockup_id: str | None,
    from_date: str | None,
    to_date: str | None,
) -> AdminStatisticsResponse:
    mockup_q = db.query(Mockup)
    res_q = db.query(Reservation)
    slot_q = db.query(AvailabilitySlot)

    if training_center_id:
        mockup_q = mockup_q.filter(Mockup.training_center_id == training_center_id)
        res_q = res_q.join(Mockup).filter(Mockup.training_center_id == training_center_id)
        slot_q = slot_q.join(Mockup).filter(Mockup.training_center_id == training_center_id)
    if mockup_id:
        res_q = res_q.filter(Reservation.mockup_id == mockup_id)
        slot_q = slot_q.filter(AvailabilitySlot.mockup_id == mockup_id)
    if from_date:
        res_q = res_q.filter(Reservation.created_at >= _parse_date(from_date, "desde"))
    if to_date:
        res_q = res_q.filter(Reservation.created_at <= _parse_date(to_date, "hasta"))

    reservations = res_q.all()
    confirmed = sum(1 for r in reservations if r.status == ReservationStatus.CONFIRMED)
    cancelled = sum(1 for r in reservations if r.status == ReservationStatus.CANCELLED)

    # Desglose por maqueta y por centro, con los mismos filtros que los totales.
    reservations_per_mockup = Counter(r.mockup_id for r in reservations)
    slots_per_mockup = dict(
        slot_q.with_entities(AvailabilitySlot.mockup_id, func.count())
        .group_by(AvailabilitySlot.mockup_id)
        .all()
    )
    scoped_q = mockup_q.options(joinedload(Mockup.training_center))
    if mockup_id:
        scoped_q = scoped_q.filter(Mockup.id == mockup_id)
    scoped_mockups = scoped_q.all()

    by_mockup = sorted(
        (
            ReservationByMockupRow(
                mockup_id=m.id,
                mockup_name=m.name,
                training_center_name=m.training_center.name,
                reservation_count=reservations_per_mockup.get(m.id, 0),
                slot_count=slots_per_mockup.get(m.id, 0),
            )
            for m in scoped_mockups
        ),
        key=lambda row: (-row.reservation_count, row.mockup_name.lower()),
    )

    by_center: dict[str, ReservationByCenterRow] = {}
    for m in scoped_mockups:
        row = by_center.setdefault(
            m.training_center_id,
            ReservationByCenterRow(
                center_id=m.training_center_id,
                center_name=m.training_center.name,
                reservation_count=0,
            ),
        )
        row.reservation_count += reservations_per_mockup.get(m.id, 0)

    return AdminStatisticsResponse(
        total_mockups=mockup_q.count(),
        total_reservations=len(reservations),
        total_slots=slot_q.count(),
        confirmed_reservations=confirmed,
        cancelled_reservations=cancelled,
        reservations_by_mockup=by_mockup,
        reservations_by_center=sorted(
            by_center.values(), key=lambda row: (-row.reservation_count, row.center_name.lower())
        ),
    )
