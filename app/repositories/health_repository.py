from sqlalchemy import text
from sqlalchemy.orm import Session


def ping(db: Session) -> None:
    """Run a lightweight query; request-scoped session cleanup remains with get_db."""
    db.execute(text("SELECT 1"))
