from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

SQLITE_DATABASE_PATH = Path(settings.sqlite_database_path).expanduser()
SQLITE_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

SQLALCHEMY_DATABASE_URL = f"sqlite:///{SQLITE_DATABASE_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)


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


enable_sqlite_foreign_keys(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
