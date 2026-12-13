"""``GET /events``: avisos en tiempo real (Server-Sent Events).

El navegador lo lee con ``fetch`` y la cabecera ``Authorization`` (no con
``EventSource``, que no admite cabeceras), así que el token no va en la URL.

- Al conectar envía ``hello`` con la versión desplegada (``REMAKET_VERSION``:
  la web la compara con la de su bundle y, si no coincide, avisa de que hay
  una versión nueva); después, los eventos de su audiencia (ver
  ``app.events``) y ``resync`` cuando se han podido perder eventos. Un
  comentario ``: ping`` cada 20 s mantiene viva la conexión en los proxies.
- Vive unos 10 minutos, y nunca más allá de la caducidad del token: el cliente
  se reconecta y se vuelve a autenticar, así que una baja, un cambio de rol o
  de centro o el fin de una suplantación se aplican solos.
- Autentica, cierra la sesión de la base de datos y después empieza a enviar:
  una conexión abierta no ocupa el pool.
"""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app import events
from app.auth.guards import AuthContext, get_auth_context
from app.config import settings
from app.dependencies import get_db
from app.event_hub import CLOSE, EventHub, Subscriber, TooManyStreams, hub

router = APIRouter()

PING_SECONDS = 20.0
#: Vida máxima de una conexión; cada una dura entre el 90 y el 100 % para que
#: los clientes no se reconecten todos a la vez.
MAX_LIFETIME_SECONDS = 600.0
#: Lo que se espera, como mucho, a que la API escuche el canal antes de ``hello``.
LISTEN_WAIT_SECONDS = 5.0


def lifetime(expires_at: datetime | None, now: datetime | None = None) -> float:
    """Segundos que vivirá una conexión: unos 10 minutos, sin pasar de la caducidad del token."""
    seconds = MAX_LIFETIME_SECONDS * random.uniform(0.9, 1.0)  # noqa: S311 - reparte las reconexiones, no es secreto
    if expires_at is not None:
        seconds = min(seconds, (expires_at - (now or datetime.now(UTC))).total_seconds())
    return max(seconds, 0.0)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def stream(
    source: EventHub, subscriber: Subscriber, seconds: float, version: str
) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    try:
        await source.wait_listening(LISTEN_WAIT_SECONDS)
        yield _sse({"type": "hello", "version": version})
        while (remaining := deadline - loop.time()) > 0:
            try:
                event = await asyncio.wait_for(subscriber.get(), min(PING_SECONDS, remaining))
            except TimeoutError:
                if deadline - loop.time() > 0:
                    yield ": ping\n\n"
                continue
            if event is CLOSE:
                break  # la API se apaga
            yield _sse(event)
    finally:
        source.unsubscribe(subscriber)


@router.get(
    "",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"text/event-stream": {}}, "description": "Stream de eventos"},
        429: {"description": "Demasiadas conexiones abiertas de este usuario"},
    },
)
async def stream_events(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    user = ctx.user
    audience = events.audience_of(user.id, user.role, user.training_center_id)
    user_id, seconds = user.id, lifetime(ctx.expires_at)
    # La sesión no se usa más: se cierra antes de empezar a enviar.
    await run_in_threadpool(db.close)
    try:
        subscriber = hub.subscribe(user_id, audience)
    except TooManyStreams:
        raise HTTPException(status_code=429, detail="Demasiadas conexiones abiertas") from None
    return StreamingResponse(
        stream(hub, subscriber, seconds, settings.remaket_version),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        # Por si el cliente se va antes de que empiece el stream.
        background=BackgroundTask(hub.unsubscribe, subscriber),
    )
