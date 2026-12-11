from __future__ import annotations

import os
from logging.config import fileConfig
from urllib.parse import quote

from alembic import context
from sqlalchemy import engine_from_config, pool

from fa26ai42_backend.db import Base
from fa26ai42_backend import models  # noqa: F401


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def database_url_from_environment() -> str:
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url
    host = os.getenv("DATABASE_HOST", "localhost")
    port = os.getenv("DATABASE_PORT", "5432")
    name = quote(os.getenv("DATABASE_NAME", "fa26ai42"), safe="")
    user = quote(os.getenv("DATABASE_USER", "fa26ai42"), safe="")
    password = os.getenv("DATABASE_PASSWORD", "")
    credentials = user + (f":{quote(password, safe='')}" if password else "")
    return f"postgresql+psycopg://{credentials}@{host}:{port}/{name}"


config.set_main_option("sqlalchemy.url", database_url_from_environment())
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

