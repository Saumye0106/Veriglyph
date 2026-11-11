"""release gate: review items replaced after a rejection (status 'superseded') no longer count

Revision ID: 0004
Revises: 0003

When a reviewer rejects an item, the engineer fixes the label in a new version and the review request gets a
replacement item; the rejected item is marked 'superseded'. The gate must then look at the replacement, not the
rejected one. Everything else in the gate is unchanged: every other item needs an approved latest decision.
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

GATE = """
CREATE OR REPLACE FUNCTION release_package_gate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM review_item
                  WHERE review_request_id = NEW.review_request_id AND status <> 'superseded') THEN
    RAISE EXCEPTION 'release gate: the review request has no items' USING ERRCODE = 'check_violation';
  END IF;
  IF EXISTS (
    SELECT 1 FROM review_item ri
     WHERE ri.review_request_id = NEW.review_request_id AND ri.status <> 'superseded'
       AND (SELECT d.outcome FROM decision d WHERE d.review_item_id = ri.id
             ORDER BY d.decided_at DESC, d.id DESC LIMIT 1) IS DISTINCT FROM 'approved'
  ) THEN
    RAISE EXCEPTION 'release gate: every review item needs an approved decision'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
"""

OLD_GATE = """
CREATE OR REPLACE FUNCTION release_package_gate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM review_item WHERE review_request_id = NEW.review_request_id) THEN
    RAISE EXCEPTION 'release gate: the review request has no items' USING ERRCODE = 'check_violation';
  END IF;
  IF EXISTS (
    SELECT 1 FROM review_item ri
     WHERE ri.review_request_id = NEW.review_request_id
       AND (SELECT d.outcome FROM decision d WHERE d.review_item_id = ri.id
             ORDER BY d.decided_at DESC, d.id DESC LIMIT 1) IS DISTINCT FROM 'approved'
  ) THEN
    RAISE EXCEPTION 'release gate: every review item needs an approved decision'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
"""


def upgrade() -> None:
    op.execute(GATE)


def downgrade() -> None:
    op.execute(OLD_GATE)
