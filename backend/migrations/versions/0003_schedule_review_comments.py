"""Add schedule-scoped review notes.

Revision ID: 0003_schedule_review_comments
Revises: 0002_analytics_published_at
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0003_schedule_review_comments"
down_revision = "0002_analytics_published_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "schedule_review_comments" in inspector.get_table_names():
        return
    op.create_table(
        "schedule_review_comments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("schedule_id", sa.String(length=36), sa.ForeignKey("publishing_schedules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_id", sa.String(length=36), sa.ForeignKey("schedule_review_comments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_schedule_review_comments_schedule_id", "schedule_review_comments", ["schedule_id"])
    op.create_index("ix_schedule_review_comments_user_id", "schedule_review_comments", ["user_id"])


def downgrade() -> None:
    # Review notes may contain collaborators' decisions; keep their history on downgrade.
    pass
