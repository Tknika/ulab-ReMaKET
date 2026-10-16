"""008 explicit ondelete policies and domain check constraints

Revision ID: 008
Revises: 007
Create Date: 2026-09-24

Solo redefine FKs (mismo nombre por defecto de Postgres) para fijar
ON DELETE RESTRICT explícito y añade CHECK constraints. No modifica,
mueve ni borra ninguna fila existente.

Si en producción ya existen filas que violarían un CHECK (p. ej. un
`position` negativo o un hueco con `ends_at <= starts_at`), la migración
fallará sin aplicar cambios: corregir esos datos antes de reintentar.
"""

from alembic import op

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── ondelete explícito (antes NO ACTION implícito) ──────────────────────
    op.drop_constraint("mockups_training_center_id_fkey", "mockups", type_="foreignkey")
    op.create_foreign_key(
        "mockups_training_center_id_fkey",
        "mockups",
        "training_centers",
        ["training_center_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("mockups_created_by_id_fkey", "mockups", type_="foreignkey")
    op.create_foreign_key(
        "mockups_created_by_id_fkey",
        "mockups",
        "users",
        ["created_by_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("users_training_center_id_fkey", "users", type_="foreignkey")
    op.create_foreign_key(
        "users_training_center_id_fkey",
        "users",
        "training_centers",
        ["training_center_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("reservations_mockup_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_mockup_id_fkey",
        "reservations",
        "mockups",
        ["mockup_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("reservations_slot_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_slot_id_fkey",
        "reservations",
        "availability_slots",
        ["slot_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("reservations_student_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_student_id_fkey",
        "reservations",
        "users",
        ["student_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # ── invariantes de dominio ───────────────────────────────────────────────
    op.create_check_constraint(
        "ck_availability_slots_ends_after_starts", "availability_slots", "ends_at > starts_at"
    )
    op.create_check_constraint(
        "ck_availability_slots_capacity_positive", "availability_slots", "capacity >= 1"
    )
    op.create_check_constraint(
        "ck_mockup_images_position_non_negative", "mockup_images", "position >= 0"
    )
    op.create_check_constraint(
        "ck_materials_position_non_negative", "materials", "position >= 0"
    )
    op.create_check_constraint(
        "ck_practices_position_non_negative", "practices", "position >= 0"
    )
    op.create_check_constraint(
        "ck_example_developments_position_non_negative",
        "example_developments",
        "position >= 0",
    )
    op.create_check_constraint(
        "ck_teaching_resources_position_non_negative", "teaching_resources", "position >= 0"
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_teaching_resources_position_non_negative", "teaching_resources", type_="check"
    )
    op.drop_constraint(
        "ck_example_developments_position_non_negative", "example_developments", type_="check"
    )
    op.drop_constraint("ck_practices_position_non_negative", "practices", type_="check")
    op.drop_constraint("ck_materials_position_non_negative", "materials", type_="check")
    op.drop_constraint(
        "ck_mockup_images_position_non_negative", "mockup_images", type_="check"
    )
    op.drop_constraint(
        "ck_availability_slots_capacity_positive", "availability_slots", type_="check"
    )
    op.drop_constraint(
        "ck_availability_slots_ends_after_starts", "availability_slots", type_="check"
    )

    op.drop_constraint("reservations_student_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_student_id_fkey", "reservations", "users", ["student_id"], ["id"]
    )
    op.drop_constraint("reservations_slot_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_slot_id_fkey",
        "reservations",
        "availability_slots",
        ["slot_id"],
        ["id"],
    )
    op.drop_constraint("reservations_mockup_id_fkey", "reservations", type_="foreignkey")
    op.create_foreign_key(
        "reservations_mockup_id_fkey", "reservations", "mockups", ["mockup_id"], ["id"]
    )

    op.drop_constraint("users_training_center_id_fkey", "users", type_="foreignkey")
    op.create_foreign_key(
        "users_training_center_id_fkey",
        "users",
        "training_centers",
        ["training_center_id"],
        ["id"],
    )

    op.drop_constraint("mockups_created_by_id_fkey", "mockups", type_="foreignkey")
    op.create_foreign_key(
        "mockups_created_by_id_fkey", "mockups", "users", ["created_by_id"], ["id"]
    )
    op.drop_constraint("mockups_training_center_id_fkey", "mockups", type_="foreignkey")
    op.create_foreign_key(
        "mockups_training_center_id_fkey",
        "mockups",
        "training_centers",
        ["training_center_id"],
        ["id"],
    )
