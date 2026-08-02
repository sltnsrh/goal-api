import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.middleware import ai_rate_limiter
from app.db import models  # noqa: F401
from app.db.database import Base, enable_sqlite_foreign_keys, get_db
from app.main import app

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
enable_sqlite_foreign_keys(engine)
TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _get_test_db():
    db = TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


Base.metadata.create_all(bind=engine)
app.dependency_overrides[get_db] = _get_test_db


@pytest.fixture(autouse=True)
def reset_ai_rate_limiter():
    """Prevent in-memory rate-limit state from leaking between tests."""
    ai_rate_limiter.reset()
    yield
    ai_rate_limiter.reset()
