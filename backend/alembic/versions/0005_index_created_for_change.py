"""index the tag that ties a draft to the change it answers

Revision ID: 0005
Revises: 0004

The work board and draft preparation look up label versions by content->>'created_for_change'. Without an index
that is a scan of every label version, and the table grows with each change. Additive only: no data or guard changes.
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX ix_label_version_created_for_change ON label_version "
               "((content ->> 'created_for_change')) WHERE (content ->> 'created_for_change') IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX ix_label_version_created_for_change")
