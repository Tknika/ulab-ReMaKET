from app.models.availability_slot import AvailabilitySlot, slot_allowed_centers
from app.models.backup_run import BackupRun
from app.models.enums import (
    DeploymentStatus,
    Language,
    LinkedAccountStatus,
    MaterialType,
    ReservationStatus,
    ResourceKind,
    Role,
)
from app.models.gateway import Gateway, GatewayBackup
from app.models.impersonation import ImpersonationRequest, ImpersonationSession
from app.models.isard_template import IsardCatalogTemplate
from app.models.linked_account import LinkedAccount, PasswordOutbox
from app.models.mockup import (
    Mockup,
    MockupDevice,
    MockupImage,
    MockupResource,
    MockupResourceTranslation,
    MockupTranslation,
)
from app.models.reservation import Reservation
from app.models.training_center import TrainingCenter
from app.models.user import User
from app.models.vm_deployment import VmDeployment

__all__ = [
    "AvailabilitySlot",
    "BackupRun",
    "DeploymentStatus",
    "Gateway",
    "GatewayBackup",
    "ImpersonationRequest",
    "ImpersonationSession",
    "IsardCatalogTemplate",
    "Language",
    "LinkedAccount",
    "LinkedAccountStatus",
    "MaterialType",
    "Mockup",
    "MockupDevice",
    "MockupImage",
    "MockupResource",
    "MockupResourceTranslation",
    "MockupTranslation",
    "PasswordOutbox",
    "Reservation",
    "ReservationStatus",
    "ResourceKind",
    "Role",
    "TrainingCenter",
    "User",
    "VmDeployment",
    "slot_allowed_centers",
]

# Hooks del ORM que publican los eventos en tiempo real y las reglas de todos los
# interesados (ver app/events/): se registran con los modelos, así que valen en la
# API y en los workers.
from app import events as _events  # noqa: F401
