"""Make plan task completion default portable.

Revision ID: 6b2d8f4a1c73
Revises: e25a5ea496ca
Create Date: 2026-07-31 12:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6b2d8f4a1c73"
down_revision: str | Sequence[str] | None = "e25a5ea496ca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_is_done_default(default: sa.ColumnElement[bool]) -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("plan_tasks") as batch_op:
            batch_op.alter_column(
                "is_done",
                existing_type=sa.Boolean(),
                existing_nullable=False,
                server_default=default,
            )
        return

    op.alter_column(
        "plan_tasks",
        "is_done",
        existing_type=sa.Boolean(),
        existing_nullable=False,
        server_default=default,
    )


def upgrade() -> None:
    """Use a portable boolean default for existing SQLite databases."""
    _set_is_done_default(sa.false())


def downgrade() -> None:
    """Restore the original SQLite default where it is valid."""
    if op.get_bind().dialect.name == "sqlite":
        _set_is_done_default(sa.text("0"))
        return

    _set_is_done_default(sa.false())
