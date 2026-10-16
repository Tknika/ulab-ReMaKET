"""007 add performance indexes on FK/filter columns

Revision ID: 007
Revises: 006
Create Date: 2026-09-24

Operación puramente aditiva (solo CREATE/DROP INDEX): no modifica datos
ni columnas existentes, por lo que no hay riesgo de pérdida de información.
"""

from alembic import op
import sqlalchemy as sa

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # reservations: filtros habituales por maqueta, alumno y rango de fechas
    op.create_index("ix_reservations_mockup_id", "reservations", ["mockup_id"])
    op.create_index("ix_reservations_student_id", "reservations", ["student_id"])
    op.create_index("ix_reservations_created_at", "reservations", ["created_at"])

    # mockups: filtro por centro (gestión) y listado público (is_published)
    op.create_index("ix_mockups_training_center_id", "mockups", ["training_center_id"])
    op.create_index(
        "ix_mockups_is_published",
        "mockups",
        ["is_published"],
        postgresql_where=sa.text("is_published = true"),
    )

    # users: filtro por centro (profesorado) y búsqueda de token de reset activo
    op.create_index("ix_users_training_center_id", "users", ["training_center_id"])
    op.create_index(
        "ix_users_password_reset_token_hash",
        "users",
        ["password_reset_token_hash"],
        postgresql_where=sa.text("password_reset_token_hash IS NOT NULL"),
    )

    # tablas hijas de mockup: selectinload consulta siempre por mockup_id IN (...)
    op.create_index("ix_mockup_images_mockup_id", "mockup_images", ["mockup_id"])
    op.create_index("ix_materials_mockup_id", "materials", ["mockup_id"])
    op.create_index("ix_practices_mockup_id", "practices", ["mockup_id"])
    op.create_index(
        "ix_example_developments_mockup_id", "example_developments", ["mockup_id"]
    )
    op.create_index(
        "ix_teaching_resources_mockup_id", "teaching_resources", ["mockup_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_teaching_resources_mockup_id", table_name="teaching_resources")
    op.drop_index("ix_example_developments_mockup_id", table_name="example_developments")
    op.drop_index("ix_practices_mockup_id", table_name="practices")
    op.drop_index("ix_materials_mockup_id", table_name="materials")
    op.drop_index("ix_mockup_images_mockup_id", table_name="mockup_images")

    op.drop_index("ix_users_password_reset_token_hash", table_name="users")
    op.drop_index("ix_users_training_center_id", table_name="users")

    op.drop_index("ix_mockups_is_published", table_name="mockups")
    op.drop_index("ix_mockups_training_center_id", table_name="mockups")

    op.drop_index("ix_reservations_created_at", table_name="reservations")
    op.drop_index("ix_reservations_student_id", table_name="reservations")
    op.drop_index("ix_reservations_mockup_id", table_name="reservations")
