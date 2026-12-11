import sys
import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# Add backend/ parent to path so app can be imported
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import models so Alembic can detect schema changes
from app.config import settings
from app.database import Base
import app.models  # noqa: F401 – triggers all model imports

# Alembic Config object
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Override sqlalchemy.url with the value from settings.
# Alembic guarda la URL en un ConfigParser, que interpreta "%" como
# interpolación: hay que escaparlo o fallan las contraseñas codificadas (%40…).
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata

# Tablas sustituidas por `mockup_resources` en la migración 009. Se conservan
# deliberadamente en la base de datos como red de seguridad (ver la cabecera de
# 009_unify_mockup_resources.py), pero ya no tienen modelo. Se excluyen de la
# autogeneración y de `alembic check` hasta que una migración las elimine.
LEGACY_TABLES = frozenset(
    {
        "materials",
        "material_translations",
        "practices",
        "practice_translations",
        "example_developments",
        "example_development_translations",
        "teaching_resources",
        "teaching_resource_translations",
    }
)


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """Excluye de la comparación modelos/BD las tablas legacy y sus objetos."""
    if type_ == "table":
        return name not in LEGACY_TABLES
    table = getattr(obj, "table", None)
    return table is None or table.name not in LEGACY_TABLES


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Los tests pasan su propia conexión (tests/conftest.py).
    connection = config.attributes.get("connection")
    if connection is not None:
        _run_migrations(connection)
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _run_migrations(connection)


def _run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_object=include_object,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
