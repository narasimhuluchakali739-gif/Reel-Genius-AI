import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def load_published_at_revision():
    revision_path = Path(__file__).parents[1] / "migrations" / "versions" / "0002_analytics_published_at.py"
    spec = importlib.util.spec_from_file_location("published_at_revision", revision_path)
    assert spec and spec.loader
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_published_at_revision_preserves_existing_column_and_data_on_upgrade_and_downgrade():
    revision = load_published_at_revision()
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE analytics (id INTEGER PRIMARY KEY, published_at DATETIME NOT NULL)"
            )
            connection.exec_driver_sql(
                "INSERT INTO analytics (id, published_at) VALUES (1, '2026-12-10 10:00:00')"
            )

            with Operations.context(MigrationContext.configure(connection)):
                revision.upgrade()

            assert any(
                "published_at" in (index.get("column_names") or [])
                for index in inspect(connection).get_indexes("analytics")
            )

            with Operations.context(MigrationContext.configure(connection)):
                revision.downgrade()

            assert "published_at" in {
                column["name"] for column in inspect(connection).get_columns("analytics")
            }
            assert connection.scalar(text("SELECT count(*) FROM analytics")) == 1
            assert connection.scalar(text("SELECT id FROM analytics")) == 1
    finally:
        engine.dispose()


def test_schedule_review_revision_is_additive_and_downgrade_preserves_notes():
    revision_path = Path(__file__).parents[1] / "migrations" / "versions" / "0003_schedule_review_comments.py"
    spec = importlib.util.spec_from_file_location("schedule_review_revision", revision_path)
    assert spec and spec.loader
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE publishing_schedules (id VARCHAR(36) PRIMARY KEY)")
            with Operations.context(MigrationContext.configure(connection)):
                revision.upgrade()
            connection.exec_driver_sql("INSERT INTO users (id) VALUES ('owner')")
            connection.exec_driver_sql("INSERT INTO publishing_schedules (id) VALUES ('schedule')")
            connection.exec_driver_sql(
                "INSERT INTO schedule_review_comments (id, schedule_id, user_id, body) "
                "VALUES ('note', 'schedule', 'owner', 'Keep the original opening')"
            )
            with Operations.context(MigrationContext.configure(connection)):
                revision.downgrade()
            assert "schedule_review_comments" in inspect(connection).get_table_names()
            assert connection.scalar(text("SELECT body FROM schedule_review_comments WHERE id = 'note'")) == "Keep the original opening"
    finally:
        engine.dispose()


def test_schedule_collaborators_revision_is_additive_and_downgrade_preserves_access():
    revision_path = Path(__file__).parents[1] / "migrations" / "versions" / "0004_schedule_collaborators.py"
    spec = importlib.util.spec_from_file_location("schedule_collaborators_revision", revision_path)
    assert spec and spec.loader
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE publishing_schedules (id VARCHAR(36) PRIMARY KEY)")
            with Operations.context(MigrationContext.configure(connection)):
                revision.upgrade()
            connection.exec_driver_sql("INSERT INTO users (id) VALUES ('reviewer')")
            connection.exec_driver_sql("INSERT INTO publishing_schedules (id) VALUES ('schedule')")
            connection.exec_driver_sql(
                "INSERT INTO schedule_collaborators (id, schedule_id, user_id) "
                "VALUES ('access', 'schedule', 'reviewer')"
            )
            with Operations.context(MigrationContext.configure(connection)):
                revision.downgrade()
            assert "schedule_collaborators" in inspect(connection).get_table_names()
            assert connection.scalar(text("SELECT user_id FROM schedule_collaborators WHERE id = 'access'")) == "reviewer"
    finally:
        engine.dispose()
