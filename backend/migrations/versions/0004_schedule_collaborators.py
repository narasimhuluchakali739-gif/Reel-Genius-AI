"""Add schedule-scoped collaborators.

Revision ID: 0004_schedule_collaborators
Revises: 0003_schedule_review_comments
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0004_schedule_collaborators"
down_revision = "0003_schedule_review_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "schedule_collaborators" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "schedule_collaborators",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("schedule_id", sa.String(length=36), sa.ForeignKey("publishing_schedules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("schedule_id", "user_id", name="uq_schedule_collaborator_user"),
    )
    op.create_index("ix_schedule_collaborators_schedule_id", "schedule_collaborators", ["schedule_id"])
    op.create_index("ix_schedule_collaborators_user_id", "schedule_collaborators", ["user_id"])


def downgrade() -> None:
    # A collaborator's review access is part of the approval audit trail; preserve it on downgrade.
    pass
