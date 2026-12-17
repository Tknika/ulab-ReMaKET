"""016 diagnóstico del túnel de los gateways

Revision ID: 016
Revises: 015
Create Date: 2026-12-17

Columnas de ``gateways`` para explicar a la administración por qué un gateway
no tiene túnel con IsardVDI: lo que comprueba su agente (si resuelve el nombre
del endpoint, a qué IP y si le responde al ping) y cuándo y desde qué IP de la
red del centro funcionó el túnel por última vez. Ver «Estado» en docs/GATEWAYS.md.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "016"
down_revision: Union[str, None] = "015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ("tunnel_dns_ok", sa.Boolean()),
    ("tunnel_endpoint_ip", sa.String()),
    ("tunnel_ping_ok", sa.Boolean()),
    ("tunnel_last_up_at", sa.DateTime(timezone=True)),
    ("tunnel_last_up_wan", sa.String()),
)


def upgrade() -> None:
    for name, type_ in COLUMNS:
        op.add_column("gateways", sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    for name, _type in reversed(COLUMNS):
        op.drop_column("gateways", name)
