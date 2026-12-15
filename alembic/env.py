"""
Alembic environment for SHOEX.

Database URL, in order: ALEMBIC_DATABASE_URL, then the app's own engine (DATABASE_URL for
PostgreSQL / Supabase, else the local SQL Server from SQL_SERVER_* settings).
Target metadata = every SQLAlchemy model in app.models, so `alembic revision --autogenerate`
compares the models with the live database.

Existing databases built from the SQL scripts: run `alembic stamp head` once, then
`alembic upgrade head` for every later revision. A brand-new empty database: `alembic upgrade head`.
"""
from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app.models  # noqa: E402,F401  (registers every table on Base.metadata)
from app.core.database import Base  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _url() -> str:
    explicit = os.getenv("ALEMBIC_DATABASE_URL", "").strip()
    if explicit:
        return explicit
    from app.core.database import engine

    return engine.url.render_as_string(hide_password=False)


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"}, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True,
                          render_as_batch=connection.dialect.name == "sqlite")
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
