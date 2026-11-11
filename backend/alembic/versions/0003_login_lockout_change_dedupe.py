"""login lockout columns and one change event per source record

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_user", sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False))
    op.add_column("app_user", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("uq_change_event_source", "change_event", ["source_system", "source_record_id"])


def downgrade() -> None:
    op.drop_constraint("uq_change_event_source", "change_event", type_="unique")
    op.drop_column("app_user", "locked_until")
    op.drop_column("app_user", "failed_logins")
