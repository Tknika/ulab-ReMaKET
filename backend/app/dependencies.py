from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.schemas.base import MAX_PAGE_SIZE, PageParams


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_page_params(
    limit: Annotated[int | None, Query(ge=1, le=MAX_PAGE_SIZE)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PageParams:
    """Parámetros de paginación opcionales para los endpoints de listado.

    Sin `limit` no se trunca el resultado, así que añadir esta dependencia no
    cambia el comportamiento existente.
    """
    return PageParams(limit=limit, offset=offset)


PageDep = Annotated[PageParams, Depends(get_page_params)]
