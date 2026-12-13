from app.models.enums import (
    DeploymentStatus,
    Language,
    LinkedAccountStatus,
    MaterialType,
    ReservationStatus,
    ResourceKind,
    Role,
)
from app.models.training_center import TrainingCenter
from app.models.user import User
from app.models.mockup import (
    Mockup,
    MockupDevice,
    MockupImage,
    MockupResource,
    MockupResourceTranslation,
    MockupTranslation,
)
from app.models.availability_slot import AvailabilitySlot, slot_allowed_centers
from app.models.reservation import Reservation
from app.models.vm_deployment import VmDeployment
from app.models.isard_template import IsardCatalogTemplate
from app.models.linked_account import LinkedAccount, PasswordOutbox
from app.models.gateway import Gateway, GatewayBackup
from app.models.backup_run import BackupRun
from app.models.impersonation import ImpersonationRequest, ImpersonationSession

__all__ = [
    "Role",
    "Language",
    "MaterialType",
    "ResourceKind",
    "ReservationStatus",
    "DeploymentStatus",
    "TrainingCenter",
    "User",
    "Mockup",
    "MockupDevice",
    "MockupImage",
    "MockupTranslation",
    "MockupResource",
    "MockupResourceTranslation",
    "AvailabilitySlot",
    "slot_allowed_centers",
    "Reservation",
    "VmDeployment",
    "IsardCatalogTemplate",
    "LinkedAccount",
    "PasswordOutbox",
    "LinkedAccountStatus",
    "Gateway",
    "GatewayBackup",
    "BackupRun",
    "ImpersonationSession",
    "ImpersonationRequest",
]

# Hooks del ORM que publican los eventos en tiempo real y las reglas de todos los
# interesados (ver app/events/): se registran con los modelos, así que valen en la
# API y en los workers.
from app import events as _events  # noqa: E402,F401
