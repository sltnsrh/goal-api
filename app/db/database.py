from pathlib import Path
from typing import Any

from sqlalchemy import MetaData, create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

DATABASE_URL = settings.database_url.get_secret_value()
database_url = make_url(DATABASE_URL)
engine_options: dict[str, Any] = {}

if database_url.get_backend_name() == "sqlite":
    if database_url.database and database_url.database != ":memory:":
        expanded_path = Path(database_url.database).expanduser()
        expanded_path.parent.mkdir(parents=True, exist_ok=True)
        database_url = database_url.set(database=str(expanded_path))
    engine_options["connect_args"] = {"check_same_thread": False}

engine = create_engine(database_url, **engine_options)


def enable_sqlite_foreign_keys(target_engine: Engine) -> None:
    """Enforce FOREIGN KEY constraints on every connection of the given engine.

    SQLite ignores foreign keys (and ON DELETE CASCADE) unless this pragma is
    set per-connection; without it, ondelete="CASCADE" on the models is
    silently a no-op. Call this for any SQLite engine that should honor the
    schema's cascade rules, including test engines.
    """

    @event.listens_for(target_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


if database_url.get_backend_name() == "sqlite":
    enable_sqlite_foreign_keys(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
