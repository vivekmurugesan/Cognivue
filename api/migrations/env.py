"""Alembic environment. Migrations run as the schema owner role, never as the app role."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import get_settings

config = context.config


def run_migrations_online() -> None:
    engine = create_engine(get_settings().database_url("owner"), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
