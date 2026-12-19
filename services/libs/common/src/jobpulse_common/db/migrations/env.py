"""Alembic environment: connects with the same settings the services use."""

from alembic import context

from jobpulse_common.config import PostgresSettings
from jobpulse_common.db import make_engine
from jobpulse_common.db.models import Base

target_metadata = Base.metadata


def run_offline() -> None:
    context.configure(
        url=PostgresSettings().sqlalchemy_url(),
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:  # tests pass their own connection
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = make_engine(PostgresSettings())
    try:
        with engine.connect() as conn:
            context.configure(connection=conn, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
