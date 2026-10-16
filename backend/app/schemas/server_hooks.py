from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CheckReservationResponse(BaseModel):
    """Respuesta del endpoint de comprobación de reserva próxima."""

    has_reservation: bool
    reservation_id: Optional[str] = None
    mockup_name: Optional[str] = None
    student_name: Optional[str] = None
    student_email: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SendVmEmailRequest(BaseModel):
    """Payload para el envío del email de acceso a la máquina virtual."""

    reservation_id: str
    vm_url: str  # URL de la VM proporcionada por el servidor externo


class SendVmEmailResponse(BaseModel):
    message: str
