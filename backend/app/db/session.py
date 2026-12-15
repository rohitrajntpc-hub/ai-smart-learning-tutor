from collections.abc import Iterator

from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import Session

from app.core.config import settings

database = make_url(settings.db_url)
connection_options = {}
if database.drivername == "postgresql+psycopg" and not settings.db_prepare_statements:
    connection_options["prepare_threshold"] = None
engine = create_engine(database, pool_pre_ping=True, connect_args=connection_options)


def get_db() -> Iterator[Session]:
    with Session(engine) as db:
        yield db
