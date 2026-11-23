from pydantic import BaseModel


class IsardTemplateResponse(BaseModel):
    """Plantilla de IsardVDI ofrecida en el selector de una maqueta."""

    id: str
    name: str
    description: str | None
    owner: str
