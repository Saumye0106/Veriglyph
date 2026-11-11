"""database guards: append-only audit and decisions, chain link, separation of duties, release gate

Revision ID: 0002
Revises: 0001

These rules live in the database so they hold even if application code is wrong or bypassed
(docs/DATABASE.md section 3, docs/SECURITY.md section 4). A superuser can still disable triggers;
that is what periodic hash anchoring is for.
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Same key the application takes before it reads the chain head (app/services/audit.py).
AUDIT_LOCK_KEY = 7466001

UPGRADE = f"""
CREATE FUNCTION block_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP
    USING ERRCODE = 'insufficient_privilege';
END $$;

-- audit_event: no UPDATE, DELETE or TRUNCATE
CREATE TRIGGER audit_event_append_only BEFORE UPDATE OR DELETE ON audit_event
  FOR EACH ROW EXECUTE FUNCTION block_change();
CREATE TRIGGER audit_event_no_truncate BEFORE TRUNCATE ON audit_event
  FOR EACH STATEMENT EXECUTE FUNCTION block_change();

-- audit_event: every insert must extend the current head. If another writer got ahead (its id is
-- larger), ask the caller to retry instead of forking or reordering the chain.
CREATE FUNCTION audit_event_check_link() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE head_id bigint; head_hash text;
BEGIN
  PERFORM pg_advisory_xact_lock({AUDIT_LOCK_KEY});
  SELECT id, hash INTO head_id, head_hash FROM audit_event ORDER BY id DESC LIMIT 1;
  IF head_hash IS NULL THEN head_hash := repeat('0', 64); head_id := 0; END IF;
  IF NEW.id <= head_id THEN
    RAISE EXCEPTION 'audit chain: id % is not after the head (%); retry', NEW.id, head_id
      USING ERRCODE = 'serialization_failure';
  END IF;
  IF NEW.prev_hash IS DISTINCT FROM head_hash THEN
    RAISE EXCEPTION 'audit chain: prev_hash does not match the current head'
      USING ERRCODE = 'integrity_constraint_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER audit_event_link BEFORE INSERT ON audit_event
  FOR EACH ROW EXECUTE FUNCTION audit_event_check_link();

-- decision: append-only, and the reviewer cannot be the author of the label version
CREATE TRIGGER decision_append_only BEFORE UPDATE OR DELETE ON decision
  FOR EACH ROW EXECUTE FUNCTION block_change();
CREATE TRIGGER decision_no_truncate BEFORE TRUNCATE ON decision
  FOR EACH STATEMENT EXECUTE FUNCTION block_change();

CREATE FUNCTION decision_check_separation() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE author uuid;
BEGIN
  SELECT lv.created_by INTO author
    FROM review_item ri JOIN label_version lv ON lv.id = ri.label_version_id
   WHERE ri.id = NEW.review_item_id;
  IF author = NEW.reviewer_id THEN
    RAISE EXCEPTION 'separation of duties: the author of a label version cannot decide on it'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER decision_separation BEFORE INSERT ON decision
  FOR EACH ROW EXECUTE FUNCTION decision_check_separation();

-- release_package: only when the latest decision of every item in the request is "approved"
CREATE FUNCTION release_package_gate() RETURNS trigger LANGUAGE plpgsql AS $$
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
CREATE TRIGGER release_package_gate_insert BEFORE INSERT ON release_package
  FOR EACH ROW EXECUTE FUNCTION release_package_gate();
CREATE TRIGGER release_package_append_only BEFORE UPDATE OR DELETE ON release_package
  FOR EACH ROW EXECUTE FUNCTION block_change();

-- rule_version: never edited. The only allowed change is closing it with effective_to.
CREATE FUNCTION rule_version_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'rule_version rows are never deleted' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF OLD.effective_to IS NOT NULL
     OR NEW.effective_to IS NULL
     OR (to_jsonb(NEW) - 'effective_to') IS DISTINCT FROM (to_jsonb(OLD) - 'effective_to') THEN
    RAISE EXCEPTION 'rule_version rows are never edited; add a new version and set effective_to on the old one'
      USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER rule_version_immutable BEFORE UPDATE OR DELETE ON rule_version
  FOR EACH ROW EXECUTE FUNCTION rule_version_immutable();

-- label_version: content is frozen once the version leaves "draft"
CREATE FUNCTION label_version_freeze() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.state <> 'draft' AND (NEW.content IS DISTINCT FROM OLD.content
       OR NEW.file_uri IS DISTINCT FROM OLD.file_uri OR NEW.file_hash IS DISTINCT FROM OLD.file_hash) THEN
    RAISE EXCEPTION 'label_version content is immutable once the state is %', OLD.state
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER label_version_freeze BEFORE UPDATE ON label_version
  FOR EACH ROW EXECUTE FUNCTION label_version_freeze();
"""

DOWNGRADE = """
DROP TRIGGER label_version_freeze ON label_version;
DROP FUNCTION label_version_freeze();
DROP TRIGGER rule_version_immutable ON rule_version;
DROP FUNCTION rule_version_immutable();
DROP TRIGGER release_package_append_only ON release_package;
DROP TRIGGER release_package_gate_insert ON release_package;
DROP FUNCTION release_package_gate();
DROP TRIGGER decision_separation ON decision;
DROP FUNCTION decision_check_separation();
DROP TRIGGER decision_no_truncate ON decision;
DROP TRIGGER decision_append_only ON decision;
DROP TRIGGER audit_event_link ON audit_event;
DROP FUNCTION audit_event_check_link();
DROP TRIGGER audit_event_no_truncate ON audit_event;
DROP TRIGGER audit_event_append_only ON audit_event;
DROP FUNCTION block_change();
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute(DOWNGRADE)
