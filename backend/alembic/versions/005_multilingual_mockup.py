"""005 multilingual mockup name/description

Revision ID: 005
Revises: 004
Create Date: 2026-05-25
"""

from alembic import op
import sqlalchemy as sa

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Create the translations table (raw SQL to avoid enum re-creation issues)
    conn.execute(sa.text("""
        CREATE TABLE mockup_translations (
            id          VARCHAR NOT NULL PRIMARY KEY,
            mockup_id   VARCHAR NOT NULL REFERENCES mockups(id) ON DELETE CASCADE,
            language    language NOT NULL,
            name        VARCHAR NOT NULL,
            short_description VARCHAR NOT NULL,
            description TEXT NOT NULL,
            CONSTRAINT uq_mockup_language UNIQUE (mockup_id, language)
        )
    """))

    # 2. Migrate existing data: every mockup becomes an ES translation
    conn.execute(sa.text("""
        INSERT INTO mockup_translations (id, mockup_id, language, name, short_description, description)
        SELECT
            gen_random_uuid()::VARCHAR,
            id,
            'ES'::language,
            name,
            short_description,
            description
        FROM mockups
    """))

    # 3. Drop the old columns from mockups
    op.drop_column("mockups", "short_description")
    op.drop_column("mockups", "description")
    # Keep "name" as canonical identifier (slug source, emails, admin lists)
    # We do NOT drop "name" — it stays as a denormalized quick-access field.


def downgrade() -> None:
    conn = op.get_bind()

    # Re-add columns
    op.add_column("mockups", sa.Column("short_description", sa.String(), nullable=True))
    op.add_column("mockups", sa.Column("description", sa.Text(), nullable=True))

    # Restore data from ES translation (best effort)
    conn.execute(sa.text("""
        UPDATE mockups m
        SET short_description = mt.short_description,
            description       = mt.description
        FROM mockup_translations mt
        WHERE mt.mockup_id = m.id AND mt.language = 'ES'
    """))

    # Make NOT NULL
    op.alter_column("mockups", "short_description", nullable=False)
    op.alter_column("mockups", "description", nullable=False)

    # Drop the translations table
    op.drop_table("mockup_translations")
