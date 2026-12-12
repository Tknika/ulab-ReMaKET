FROM python:3.12.16-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt --prefix=/install

FROM python:3.12.16-slim AS runner
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/install/lib/python3.12/site-packages \
    PATH=/install/bin:$PATH

COPY --from=builder /install /install
COPY ./app ./app
COPY alembic/ alembic/
COPY alembic.ini seed.py init_storage.py isard_base_templates.py ./

# Ejecutar como usuario no root
RUN useradd -m appuser && chown -R appuser /app
USER appuser

# Versión desplegada (el commit; ver docs/DESPLIEGUE.md). La misma que el bundle
# de la web: si no coinciden, la web avisa de que hay una versión nueva. Al
# final, para que cambiarla no rehaga las capas anteriores.
ARG REMAKET_VERSION=dev
ENV REMAKET_VERSION=$REMAKET_VERSION

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "4004"]
