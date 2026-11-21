"""proposals to lower a rule's severity, which a second person must approve

Revision ID: 0006
Revises: 0005

Additive: one new table. Rule versions stay immutable and are only created when a proposal is approved.
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE rule_change_proposal (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            rule_id uuid NOT NULL REFERENCES rule(id) ON DELETE RESTRICT,
            payload jsonb NOT NULL,
            reason text NOT NULL,
            proposed_by uuid NOT NULL REFERENCES app_user(id) ON DELETE RESTRICT,
            proposed_at timestamptz NOT NULL DEFAULT now(),
            status text NOT NULL DEFAULT 'pending',
            decided_by uuid REFERENCES app_user(id) ON DELETE RESTRICT,
            decided_at timestamptz,
            decision_comment text,
            CONSTRAINT rule_change_proposal_status CHECK (status IN ('pending','approved','rejected')),
            CONSTRAINT rule_change_proposal_other_person CHECK (decided_by IS NULL OR decided_by <> proposed_by),
            CONSTRAINT rule_change_proposal_decided CHECK ((status = 'pending') = (decided_by IS NULL))
        )""")
    op.execute("CREATE INDEX ix_rule_change_proposal_status ON rule_change_proposal (status, proposed_at)")


def downgrade() -> None:
    op.execute("DROP TABLE rule_change_proposal")
