from alembic import context
from sqlalchemy import create_engine, pool

from app.core.database import database_url
from app.models.db import Base


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(
            url=database_url(), target_metadata=Base.metadata, literal_binds=True
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(
        database_url(), poolclass=pool.NullPool, connect_args={"connect_timeout": 3}
    )
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
