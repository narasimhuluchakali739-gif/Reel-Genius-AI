"""Store the original publish time used by timing recommendations."""

import sqlalchemy as sa
from alembic import op

revision = "0002_analytics_published_at"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("analytics")}
    # Revision 0001 creates tables from current model metadata, which can already
    # contain this column on a fresh install. Existing databases may also have it.
    if "published_at" not in columns:
        op.add_column("analytics", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))

    indexes = sa.inspect(bind).get_indexes("analytics")
    if not any("published_at" in (index.get("column_names") or []) for index in indexes):
        op.create_index("ix_analytics_published_at", "analytics", ["published_at"])


def downgrade() -> None:
    # Revision 0001 creates tables from the current model metadata, so some
    # databases had this column and index before revision 0002 ran. There is no
    # reliable way to know whether 0002 owns the data; keep the additive schema
    # on downgrade rather than deleting existing publish timestamps.
    pass
