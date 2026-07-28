from pathlib import Path

from sqlalchemy import create_engine, inspect

from alembic import command
from alembic.config import Config


def test_upgrade_head_creates_current_schema(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'migration.db'}")
    config = Config("alembic.ini")

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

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
