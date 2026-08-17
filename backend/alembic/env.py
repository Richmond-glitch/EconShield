"""
Alembic environment configuration for EconShield.

This file is run by Alembic on every migration command.  It loads
DATABASE_URL from the same .env file that database.py uses, and
imports Base.metadata so autogenerate can detect model changes.
"""

from logging.config import fileConfig
import os
import sys

from sqlalchemy import engine_from_config, pool
from alembic import context

# ── Ensure the backend directory is on sys.path so that
#    'from database import Base' works (Alembic runs from
#    the backend/ directory, but just in case) ───────────────────
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# ── Load .env so DATABASE_URL is available ──────────────────────
from dotenv import load_dotenv
load_dotenv()

# ── Import Base and ALL models so Base.metadata knows about them ─
# The User model must be imported (directly or transitively) before
# autogenerate runs, otherwise Alembic won't see the 'users' table.
from database import Base
import models  # noqa: F401 — triggers models/__init__.py which imports User

# ── Alembic Config object ──────────────────────────────────────
config = context.config

# Override sqlalchemy.url from the DATABASE_URL env var
# (instead of hardcoding it in alembic.ini)
database_url = os.getenv("DATABASE_URL")
if database_url:
    config.set_main_option("sqlalchemy.url", database_url)

# Set up Python logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ── Point Alembic at our models' metadata ──────────────────────
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (no DB connection needed)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connects to the database)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
