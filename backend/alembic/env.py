"""Alembic environment for Global ERP SaaS Milestone 1 (Rev 6).

Database URL is supplied strictly via `ERP_DATABASE_URL` environment variable
(never hardcoded credentials). Migrations creating/updating `erp_auth.*`
SECURITY DEFINER functions must be executed by the deploy-time bootstrap
superuser per Rev 6 §1.1 so runtime/definer roles never hold CREATE privileges.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def _get_url() -> str:
    url = os.environ.get("ERP_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("ERP_DATABASE_URL environment variable must be set for Alembic.")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    cfg_section = config.get_section(config.config_ini_section, {})
    cfg_section["sqlalchemy.url"] = _get_url()
    connectable = engine_from_config(
        cfg_section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
