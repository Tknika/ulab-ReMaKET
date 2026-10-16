"""Multilingual documents: add translation subtables for materials, practices, examples and teaching_resources

Revision ID: 004
Revises: 003
Create Date: 2026-05-25 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()

    # ══════════════════════════════════════════════════════════════════════
    # MATERIALS
    # ══════════════════════════════════════════════════════════════════════

    op.add_column("materials", sa.Column("position", sa.Integer(), nullable=True))

    # Crear tabla de traducciones via SQL para no recrear los enums existentes
    conn.execute(sa.text("""
        CREATE TABLE material_translations (
            id          VARCHAR NOT NULL PRIMARY KEY,
            material_id VARCHAR NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
            language    language NOT NULL,
            title       VARCHAR NOT NULL,
            description VARCHAR,
            type        materialtype NOT NULL,
            url         VARCHAR NOT NULL,
            CONSTRAINT uq_material_language UNIQUE (material_id, language)
        )
    """))

    # Asignar posición por orden de creación dentro de cada mockup
    conn.execute(sa.text("""
        UPDATE materials m
        SET position = sub.rn - 1
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY mockup_id ORDER BY created_at) AS rn
            FROM materials
        ) sub
        WHERE m.id = sub.id
    """))

    # Migrar datos: cada fila tiene su idioma propio en la columna language
    conn.execute(sa.text("""
        INSERT INTO material_translations (id, material_id, language, title, description, type, url)
        SELECT gen_random_uuid()::text, id, language, title, description, type, url
        FROM materials
        WHERE title IS NOT NULL AND title <> '' AND url IS NOT NULL AND url <> ''
    """))

    op.drop_column("materials", "title")
    op.drop_column("materials", "description")
    op.drop_column("materials", "type")
    op.drop_column("materials", "language")
    op.drop_column("materials", "url")
    op.alter_column("materials", "position", nullable=False, server_default="0")

    # ══════════════════════════════════════════════════════════════════════
    # PRACTICES
    # ══════════════════════════════════════════════════════════════════════

    op.add_column("practices", sa.Column("position", sa.Integer(), nullable=True))

    conn.execute(sa.text("""
        CREATE TABLE practice_translations (
            id          VARCHAR NOT NULL PRIMARY KEY,
            practice_id VARCHAR NOT NULL REFERENCES practices(id) ON DELETE CASCADE,
            language    language NOT NULL,
            title       VARCHAR NOT NULL,
            description TEXT NOT NULL,
            pdf_url     VARCHAR NOT NULL,
            CONSTRAINT uq_practice_language UNIQUE (practice_id, language)
        )
    """))

    conn.execute(sa.text("""
        UPDATE practices p
        SET position = sub.rn - 1
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY mockup_id ORDER BY created_at) AS rn
            FROM practices
        ) sub
        WHERE p.id = sub.id
    """))

    conn.execute(sa.text("""
        INSERT INTO practice_translations (id, practice_id, language, title, description, pdf_url)
        SELECT gen_random_uuid()::text, id, 'ES'::language, title,
               COALESCE(NULLIF(description, ''), '-'), pdf_url
        FROM practices
        WHERE title IS NOT NULL AND title <> ''
    """))

    op.drop_column("practices", "title")
    op.drop_column("practices", "description")
    op.drop_column("practices", "pdf_url")
    op.alter_column("practices", "position", nullable=False, server_default="0")

    # ══════════════════════════════════════════════════════════════════════
    # EXAMPLE DEVELOPMENTS
    # ══════════════════════════════════════════════════════════════════════

    op.add_column("example_developments", sa.Column("position", sa.Integer(), nullable=True))

    conn.execute(sa.text("""
        CREATE TABLE example_development_translations (
            id         VARCHAR NOT NULL PRIMARY KEY,
            example_id VARCHAR NOT NULL REFERENCES example_developments(id) ON DELETE CASCADE,
            language   language NOT NULL,
            title      VARCHAR NOT NULL,
            description TEXT NOT NULL,
            pdf_url    VARCHAR NOT NULL,
            CONSTRAINT uq_example_language UNIQUE (example_id, language)
        )
    """))

    conn.execute(sa.text("""
        UPDATE example_developments e
        SET position = sub.rn - 1
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY mockup_id ORDER BY created_at) AS rn
            FROM example_developments
        ) sub
        WHERE e.id = sub.id
    """))

    conn.execute(sa.text("""
        INSERT INTO example_development_translations (id, example_id, language, title, description, pdf_url)
        SELECT gen_random_uuid()::text, id, 'ES'::language, title,
               COALESCE(NULLIF(description, ''), '-'), pdf_url
        FROM example_developments
        WHERE title IS NOT NULL AND title <> ''
    """))

    op.drop_column("example_developments", "title")
    op.drop_column("example_developments", "description")
    op.drop_column("example_developments", "pdf_url")
    op.alter_column("example_developments", "position", nullable=False, server_default="0")

    # ══════════════════════════════════════════════════════════════════════
    # TEACHING RESOURCES
    # ══════════════════════════════════════════════════════════════════════

    op.add_column("teaching_resources", sa.Column("position", sa.Integer(), nullable=True))

    conn.execute(sa.text("""
        CREATE TABLE teaching_resource_translations (
            id                   VARCHAR NOT NULL PRIMARY KEY,
            teaching_resource_id VARCHAR NOT NULL REFERENCES teaching_resources(id) ON DELETE CASCADE,
            language             language NOT NULL,
            title                VARCHAR NOT NULL,
            description          TEXT NOT NULL,
            pdf_url              VARCHAR NOT NULL,
            CONSTRAINT uq_teaching_resource_language UNIQUE (teaching_resource_id, language)
        )
    """))

    conn.execute(sa.text("""
        UPDATE teaching_resources t
        SET position = sub.rn - 1
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY mockup_id ORDER BY created_at) AS rn
            FROM teaching_resources
        ) sub
        WHERE t.id = sub.id
    """))

    conn.execute(sa.text("""
        INSERT INTO teaching_resource_translations (id, teaching_resource_id, language, title, description, pdf_url)
        SELECT gen_random_uuid()::text, id, 'ES'::language, title,
               COALESCE(NULLIF(description, ''), '-'), pdf_url
        FROM teaching_resources
        WHERE title IS NOT NULL AND title <> ''
    """))

    op.drop_column("teaching_resources", "title")
    op.drop_column("teaching_resources", "description")
    op.drop_column("teaching_resources", "pdf_url")
    op.alter_column("teaching_resources", "position", nullable=False, server_default="0")


def downgrade() -> None:
    # ── teaching_resources ─────────────────────────────────────────────────
    op.execute("DROP TABLE IF EXISTS teaching_resource_translations")
    op.drop_column("teaching_resources", "position")
    op.add_column("teaching_resources", sa.Column("title", sa.String(), nullable=False, server_default=""))
    op.add_column("teaching_resources", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("teaching_resources", sa.Column("pdf_url", sa.String(), nullable=False, server_default=""))

    # ── example_developments ───────────────────────────────────────────────
    op.execute("DROP TABLE IF EXISTS example_development_translations")
    op.drop_column("example_developments", "position")
    op.add_column("example_developments", sa.Column("title", sa.String(), nullable=False, server_default=""))
    op.add_column("example_developments", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("example_developments", sa.Column("pdf_url", sa.String(), nullable=False, server_default=""))

    # ── practices ──────────────────────────────────────────────────────────
    op.execute("DROP TABLE IF EXISTS practice_translations")
    op.drop_column("practices", "position")
    op.add_column("practices", sa.Column("title", sa.String(), nullable=False, server_default=""))
    op.add_column("practices", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("practices", sa.Column("pdf_url", sa.String(), nullable=False, server_default=""))

    # ── materials ──────────────────────────────────────────────────────────
    op.execute("DROP TABLE IF EXISTS material_translations")
    op.drop_column("materials", "position")
    op.add_column("materials", sa.Column("title", sa.String(), nullable=False, server_default=""))
    op.add_column("materials", sa.Column("description", sa.String(), nullable=True))
    op.add_column("materials", sa.Column("type", sa.String(), nullable=False, server_default="PDF"))
    op.add_column("materials", sa.Column("language", sa.String(), nullable=False, server_default="ES"))
    op.add_column("materials", sa.Column("url", sa.String(), nullable=False, server_default=""))
