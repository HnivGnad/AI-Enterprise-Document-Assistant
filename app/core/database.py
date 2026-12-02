import os
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.exc import ArgumentError


class DatabaseConfigurationError(ValueError):
    pass


def database_url() -> URL:
    try:
        url = make_url(os.environ.get("DATABASE_URL", ""))
    except (ArgumentError, ValueError):
        raise DatabaseConfigurationError(
            "Configure a PostgreSQL database URL"
        ) from None
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise DatabaseConfigurationError("Configure a PostgreSQL database URL")
    return url


@lru_cache(maxsize=1)
def database_engine() -> Engine:
    return create_engine(
        database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )
