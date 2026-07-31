import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from alembic.config import Config

POSTGRES_TEST_DATABASE_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")
BASELINE_REVISION = "e25a5ea496ca"
CURRENT_REVISION = "6b2d8f4a1c73"


def _upgrade(engine, revision: str = "head") -> None:
    config = Config("alembic.ini")

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def _assert_current_schema(engine) -> None:
    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == {
        "alembic_version",
        "goals",
        "plan_tasks",
        "plans",
        "reviews",
    }
    expected_indexes = {
        "plans": {"ix_plans_goal_id"},
        "plan_tasks": {"ix_plan_tasks_plan_id"},
        "reviews": {"ix_reviews_goal_id", "ix_reviews_plan_id"},
    }
    for table_name, index_names in expected_indexes.items():
        assert {index["name"] for index in inspector.get_indexes(table_name)} == index_names
    expected_primary_keys = {
        "goals": "pk_goals",
        "plans": "pk_plans",
        "plan_tasks": "pk_plan_tasks",
        "reviews": "pk_reviews",
    }
    for table_name, constraint_name in expected_primary_keys.items():
        assert inspector.get_pk_constraint(table_name)["name"] == constraint_name

    expected_foreign_keys = {
        "plans": {"fk_plans_goal_id_goals"},
        "plan_tasks": {"fk_plan_tasks_plan_id_plans"},
        "reviews": {"fk_reviews_goal_id_goals", "fk_reviews_plan_id_plans"},
    }
    for table_name, constraint_names in expected_foreign_keys.items():
        foreign_keys = inspector.get_foreign_keys(table_name)
        assert {foreign_key["name"] for foreign_key in foreign_keys} == constraint_names
        assert {foreign_key["options"].get("ondelete") for foreign_key in foreign_keys} == {
            "CASCADE"
        }
    _assert_is_done_server_default(engine)


def _assert_is_done_server_default(engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO goals "
                "(id, goal, deadline_months, weekly_hours, current_level) "
                "VALUES ('goal-id', 'Build a reliable API', 12, 10, 'Backend developer')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO plans "
                "(id, goal_id, current_phase, milestones_json, input_snapshot_json) "
                "VALUES ('plan-id', 'goal-id', 'Foundation', '[]', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO plan_tasks (id, plan_id, title, position) "
                "VALUES ('task-id', 'plan-id', 'Configure migrations', 1)"
            )
        )
        is_done = connection.execute(
            text("SELECT is_done FROM plan_tasks WHERE id = 'task-id'")
        ).scalar_one()

    assert bool(is_done) is False


def test_upgrade_head_creates_current_sqlite_schema(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'migration.db'}")

    _upgrade(engine)

    _assert_current_schema(engine)


def test_upgrade_from_baseline_updates_sqlite_schema(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'migration.db'}")

    _upgrade(engine, BASELINE_REVISION)
    _upgrade(engine)

    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert revision == CURRENT_REVISION
    _assert_current_schema(engine)


@pytest.mark.skipif(
    POSTGRES_TEST_DATABASE_URL is None,
    reason="POSTGRES_TEST_DATABASE_URL is not configured",
)
def test_upgrade_head_creates_current_postgresql_schema():
    database_url = make_url(POSTGRES_TEST_DATABASE_URL)
    if database_url.database is None or not database_url.database.endswith("_test"):
        pytest.fail("POSTGRES_TEST_DATABASE_URL must point to a dedicated *_test database")

    engine = create_engine(database_url)

    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))

    _upgrade(engine)

    _assert_current_schema(engine)
