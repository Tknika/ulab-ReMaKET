"""009 unify mockup resources into a single polymorphic table

Revision ID: 009
Revises: 008
Create Date: 2026-09-24

Unifica `materials`, `practices`, `example_developments` y `teaching_resources`
(junto con sus cuatro tablas de traducción) en `mockup_resources` +
`mockup_resource_translations`, discriminadas por la columna `kind`.

SEGURIDAD DE DATOS
------------------
1. Los IDs originales se conservan en las filas copiadas.
2. Las tablas antiguas **no se eliminan**: quedan intactas como red de
   seguridad. Si algo fallase tras el despliegue, los datos originales siguen
   accesibles y esta migración es reversible con `alembic downgrade 008`.
3. Se puede eliminar el legado en el futuro con una migración aparte
   (`DROP TABLE materials, material_translations, ...`) una vez validado el
   nuevo esquema en producción.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009"
down_revision: Union[str, None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (tabla_padre, tabla_traducciones, fk_traduccion, kind)
_LEGACY_RESOURCES = (
    ("materials", "material_translations", "material_id", "MATERIAL"),
    ("practices", "practice_translations", "practice_id", "PRACTICE"),
    ("example_developments", "example_development_translations", "example_id", "EXAMPLE"),
    (
        "teaching_resources",
        "teaching_resource_translations",
        "teaching_resource_id",
        "TEACHING_RESOURCE",
    ),
)


def upgrade() -> None:
    conn = op.get_bind()

    # Se crea el enum con SQL directo (igual que 004) para no recrear los tipos
    # `language` / `materialtype` que ya existen desde 001.
    conn.execute(sa.text("CREATE TYPE resourcekind AS ENUM "
                         "('MATERIAL', 'PRACTICE', 'EXAMPLE', 'TEACHING_RESOURCE')"))

    conn.execute(sa.text("""
        CREATE TABLE mockup_resources (
            id         VARCHAR NOT NULL PRIMARY KEY,
            mockup_id  VARCHAR NOT NULL REFERENCES mockups(id) ON DELETE CASCADE,
            kind       resourcekind NOT NULL,
            position   INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT ck_mockup_resources_position_non_negative CHECK (position >= 0)
        )
    """))
    conn.execute(sa.text("CREATE INDEX ix_mockup_resources_mockup_id ON mockup_resources (mockup_id)"))
    conn.execute(sa.text(
        "CREATE INDEX ix_mockup_resources_mockup_kind "
        "ON mockup_resources (mockup_id, kind, position)"
    ))

    conn.execute(sa.text("""
        CREATE TABLE mockup_resource_translations (
            id            VARCHAR NOT NULL PRIMARY KEY,
            resource_id   VARCHAR NOT NULL REFERENCES mockup_resources(id) ON DELETE CASCADE,
            language      language NOT NULL,
            title         VARCHAR NOT NULL,
            description   TEXT,
            resource_type materialtype,
            url           VARCHAR,
            pdf_url       VARCHAR,
            CONSTRAINT uq_resource_language UNIQUE (resource_id, language),
            CONSTRAINT ck_mockup_resource_translations_single_location
                CHECK (NOT (url IS NOT NULL AND pdf_url IS NOT NULL))
        )
    """))

    # ── Copia de datos conservando los IDs originales ────────────────────────
    for parent, _translations, _fk, kind in _LEGACY_RESOURCES:
        conn.execute(
            sa.text(
                f"""
                INSERT INTO mockup_resources (id, mockup_id, kind, position, created_at)
                SELECT id, mockup_id, '{kind}'::resourcekind, COALESCE(position, 0), created_at
                FROM {parent}
                """
            )
        )

    # Materiales: `type` → `resource_type`, `url` → `url`.
    conn.execute(
        sa.text(
            """
            INSERT INTO mockup_resource_translations
                (id, resource_id, language, title, description, resource_type, url, pdf_url)
            SELECT id, material_id, language, title, description, type, url, NULL
            FROM material_translations
            """
        )
    )

    # Prácticas, ejemplos y recursos docentes: `pdf_url` → `pdf_url`.
    for _parent, translations, fk, _kind in _LEGACY_RESOURCES[1:]:
        conn.execute(
            sa.text(
                f"""
                INSERT INTO mockup_resource_translations
                    (id, resource_id, language, title, description, resource_type, url, pdf_url)
                SELECT id, {fk}, language, title, description, NULL, NULL, pdf_url
                FROM {translations}
                """
            )
        )


def downgrade() -> None:
    # Las tablas antiguas nunca se eliminaron, así que basta con retirar el
    # esquema nuevo para volver al estado previo.
    op.drop_table("mockup_resource_translations")
    op.drop_index("ix_mockup_resources_mockup_kind", table_name="mockup_resources")
    op.drop_index("ix_mockup_resources_mockup_id", table_name="mockup_resources")
    op.drop_table("mockup_resources")
    op.execute("DROP TYPE IF EXISTS resourcekind")
