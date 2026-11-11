"""initial schema: every table in docs/DATABASE.md plus the pgvector extension

Revision ID: 0001
Revises:
"""
from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('app_user',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('email', sa.Text(), nullable=False),
    sa.Column('display_name', sa.Text(), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('admin', 'regulatory', 'labeling_engineer', 'qa_reviewer', 'auditor')", name=op.f('ck_app_user_role')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_app_user')),
    sa.UniqueConstraint('email', name=op.f('uq_app_user_email'))
    )
    op.create_table('change_event',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('type', sa.Text(), nullable=False),
    sa.Column('source_system', sa.Text(), nullable=False),
    sa.Column('source_record_id', sa.Text(), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('status', sa.Text(), server_default='received', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_change_event'))
    )
    op.create_table('language',
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_language'))
    )
    op.create_table('market',
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('regime', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_market'))
    )
    op.create_table('product',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('device_class', sa.Text(), nullable=True),
    sa.Column('source_system', sa.Text(), nullable=False),
    sa.Column('source_record_id', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_product')),
    sa.UniqueConstraint('code', name=op.f('uq_product_code'))
    )
    op.create_table('rule',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('check_type', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('hard', 'soft')", name=op.f('ck_rule_kind')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rule')),
    sa.UniqueConstraint('code', name=op.f('uq_rule_code'))
    )
    op.create_table('approved_text',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('language_code', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('source_text_id', sa.Uuid(), nullable=True),
    sa.Column('source_version', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('effective_from', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['language_code'], ['language.code'], name=op.f('fk_approved_text_language_code_language'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['source_text_id'], ['approved_text.id'], name=op.f('fk_approved_text_source_text_id_approved_text'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_approved_text'))
    )
    op.create_index(op.f('ix_approved_text_source_text_id'), 'approved_text', ['source_text_id'], unique=False)
    op.create_table('audit_event',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actor_id', sa.Uuid(), nullable=True),
    sa.Column('actor_type', sa.Text(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('object_type', sa.Text(), nullable=False),
    sa.Column('object_id', sa.Text(), nullable=False),
    sa.Column('before', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('after', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('prev_hash', sa.String(length=64), nullable=False),
    sa.Column('hash', sa.String(length=64), nullable=False),
    sa.CheckConstraint("actor_type IN ('user', 'agent', 'system')", name=op.f('ck_audit_event_actor_type')),
    sa.ForeignKeyConstraint(['actor_id'], ['app_user.id'], name=op.f('fk_audit_event_actor_id_app_user'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_event')),
    sa.UniqueConstraint('hash', name=op.f('uq_audit_event_hash')),
    sa.UniqueConstraint('prev_hash', name=op.f('uq_audit_event_prev_hash'))
    )
    op.create_index('ix_audit_event_object', 'audit_event', ['object_type', 'object_id'], unique=False)
    op.create_index('ix_audit_event_occurred_at', 'audit_event', ['occurred_at'], unique=False)
    op.create_table('product_field',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('product_id', sa.Uuid(), nullable=False),
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('value', sa.Text(), nullable=False),
    sa.Column('unit', sa.Text(), nullable=True),
    sa.Column('source_system', sa.Text(), nullable=False),
    sa.Column('source_record_id', sa.Text(), nullable=False),
    sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
    sa.Column('valid_to', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['product_id'], ['product.id'], name=op.f('fk_product_field_product_id_product'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_product_field'))
    )
    op.create_index(op.f('ix_product_field_product_id'), 'product_field', ['product_id'], unique=False)
    op.create_index('uq_product_field_current', 'product_field', ['product_id', 'key'], unique=True, postgresql_where=sa.text('valid_to IS NULL'))
    op.create_table('review_request',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('change_event_id', sa.Uuid(), nullable=False),
    sa.Column('opened_by', sa.Uuid(), nullable=False),
    sa.Column('opened_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('status', sa.Text(), server_default='open', nullable=False),
    sa.ForeignKeyConstraint(['change_event_id'], ['change_event.id'], name=op.f('fk_review_request_change_event_id_change_event'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['opened_by'], ['app_user.id'], name=op.f('fk_review_request_opened_by_app_user'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_review_request'))
    )
    op.create_index(op.f('ix_review_request_change_event_id'), 'review_request', ['change_event_id'], unique=False)
    op.create_table('rule_version',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('rule_id', sa.Uuid(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('params', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('applies_to', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('severity', sa.Text(), nullable=False),
    sa.Column('citation_doc', sa.Text(), nullable=True),
    sa.Column('citation_clause', sa.Text(), nullable=True),
    sa.Column('citation_version', sa.Text(), nullable=True),
    sa.Column('source_url', sa.Text(), nullable=True),
    sa.Column('effective_from', sa.DateTime(timezone=True), nullable=False),
    sa.Column('effective_to', sa.DateTime(timezone=True), nullable=True),
    sa.Column('supersedes_id', sa.Uuid(), nullable=True),
    sa.ForeignKeyConstraint(['rule_id'], ['rule.id'], name=op.f('fk_rule_version_rule_id_rule'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['supersedes_id'], ['rule_version.id'], name=op.f('fk_rule_version_supersedes_id_rule_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rule_version')),
    sa.UniqueConstraint('rule_id', 'version_no', name='uq_rule_version_no')
    )
    op.create_index('ix_rule_version_effective', 'rule_version', ['rule_id', 'effective_from'], unique=False)
    op.create_table('terminology',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('language_code', sa.Text(), nullable=False),
    sa.Column('term', sa.Text(), nullable=False),
    sa.Column('preferred_translation', sa.Text(), nullable=False),
    sa.Column('concept_key', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['language_code'], ['language.code'], name=op.f('fk_terminology_language_code_language'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_terminology'))
    )
    op.create_table('variant',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('product_id', sa.Uuid(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.ForeignKeyConstraint(['product_id'], ['product.id'], name=op.f('fk_variant_product_id_product'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_variant')),
    sa.UniqueConstraint('code', name=op.f('uq_variant_code'))
    )
    op.create_index(op.f('ix_variant_product_id'), 'variant', ['product_id'], unique=False)
    op.create_table('label',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('variant_id', sa.Uuid(), nullable=False),
    sa.Column('market_code', sa.Text(), nullable=False),
    sa.Column('language_code', sa.Text(), nullable=False),
    sa.Column('packaging_level', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), server_default='draft', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("packaging_level IN ('unit', 'box', 'shipper')", name=op.f('ck_label_packaging_level')),
    sa.ForeignKeyConstraint(['language_code'], ['language.code'], name=op.f('fk_label_language_code_language'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['market_code'], ['market.code'], name=op.f('fk_label_market_code_market'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['variant_id'], ['variant.id'], name=op.f('fk_label_variant_id_variant'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_label')),
    sa.UniqueConstraint('variant_id', 'market_code', 'language_code', 'packaging_level', name='uq_label_key')
    )
    op.create_table('llm_call_log',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('audit_event_id', sa.BigInteger(), nullable=False),
    sa.Column('model', sa.Text(), nullable=False),
    sa.Column('prompt_hash', sa.Text(), nullable=False),
    sa.Column('prompt', sa.Text(), nullable=False),
    sa.Column('passage_ids', postgresql.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
    sa.Column('response', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['audit_event_id'], ['audit_event.id'], name=op.f('fk_llm_call_log_audit_event_id_audit_event'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_llm_call_log'))
    )
    op.create_index(op.f('ix_llm_call_log_audit_event_id'), 'llm_call_log', ['audit_event_id'], unique=False)
    op.create_table('release_package',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('review_request_id', sa.Uuid(), nullable=False),
    sa.Column('manifest', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('package_uri', sa.Text(), nullable=False),
    sa.Column('content_hash', sa.Text(), nullable=False),
    sa.Column('released_by', sa.Uuid(), nullable=False),
    sa.Column('released_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['released_by'], ['app_user.id'], name=op.f('fk_release_package_released_by_app_user'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['review_request_id'], ['review_request.id'], name=op.f('fk_release_package_review_request_id_review_request'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_release_package'))
    )
    op.create_index(op.f('ix_release_package_review_request_id'), 'release_package', ['review_request_id'], unique=False)
    op.create_table('rule_passage',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('rule_version_id', sa.Uuid(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=1024), nullable=False),
    sa.ForeignKeyConstraint(['rule_version_id'], ['rule_version.id'], name=op.f('fk_rule_passage_rule_version_id_rule_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_rule_passage'))
    )
    op.create_index('ix_rule_passage_embedding', 'rule_passage', ['embedding'], unique=False, postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index(op.f('ix_rule_passage_rule_version_id'), 'rule_passage', ['rule_version_id'], unique=False)
    op.create_table('impact_item',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('change_event_id', sa.Uuid(), nullable=False),
    sa.Column('label_id', sa.Uuid(), nullable=False),
    sa.Column('required_action', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('origin', sa.Text(), nullable=False),
    sa.Column('accepted', sa.Boolean(), nullable=True),
    sa.Column('path', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.CheckConstraint("origin IN ('deterministic', 'llm_suggested')", name=op.f('ck_impact_item_origin')),
    sa.ForeignKeyConstraint(['change_event_id'], ['change_event.id'], name=op.f('fk_impact_item_change_event_id_change_event'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['label_id'], ['label.id'], name=op.f('fk_impact_item_label_id_label'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_impact_item'))
    )
    op.create_index(op.f('ix_impact_item_change_event_id'), 'impact_item', ['change_event_id'], unique=False)
    op.create_index(op.f('ix_impact_item_label_id'), 'impact_item', ['label_id'], unique=False)
    op.create_table('label_version',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('label_id', sa.Uuid(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('content', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('file_uri', sa.Text(), nullable=True),
    sa.Column('file_hash', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('state', sa.Text(), server_default='draft', nullable=False),
    sa.CheckConstraint("state IN ('draft', 'checked', 'in_review', 'approved', 'released', 'rejected')", name=op.f('ck_label_version_state')),
    sa.ForeignKeyConstraint(['created_by'], ['app_user.id'], name=op.f('fk_label_version_created_by_app_user'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['label_id'], ['label.id'], name=op.f('fk_label_version_label_id_label'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_label_version')),
    sa.UniqueConstraint('label_id', 'version_no', name='uq_label_version_no')
    )
    op.create_index(op.f('ix_label_version_label_id'), 'label_version', ['label_id'], unique=False)
    op.create_table('check_run',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('label_version_id', sa.Uuid(), nullable=False),
    sa.Column('rule_base_hash', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['label_version_id'], ['label_version.id'], name=op.f('fk_check_run_label_version_id_label_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_check_run'))
    )
    op.create_index(op.f('ix_check_run_label_version_id'), 'check_run', ['label_version_id'], unique=False)
    op.create_table('label_element',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('label_version_id', sa.Uuid(), nullable=False),
    sa.Column('element_key', sa.Text(), nullable=False),
    sa.Column('element_type', sa.Text(), nullable=False),
    sa.Column('value', sa.Text(), nullable=False),
    sa.Column('locale', sa.Text(), nullable=True),
    sa.Column('bbox', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ocr_confidence', sa.Numeric(precision=5, scale=4), nullable=True),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.CheckConstraint("element_type IN ('text', 'symbol', 'udi_hri', 'udi_barcode', 'warning', 'date', 'identifier')", name=op.f('ck_label_element_element_type')),
    sa.ForeignKeyConstraint(['label_version_id'], ['label_version.id'], name=op.f('fk_label_element_label_version_id_label_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_label_element'))
    )
    op.create_index(op.f('ix_label_element_label_version_id'), 'label_element', ['label_version_id'], unique=False)
    op.create_table('review_item',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('review_request_id', sa.Uuid(), nullable=False),
    sa.Column('label_version_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.Text(), server_default='pending', nullable=False),
    sa.ForeignKeyConstraint(['label_version_id'], ['label_version.id'], name=op.f('fk_review_item_label_version_id_label_version'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['review_request_id'], ['review_request.id'], name=op.f('fk_review_item_review_request_id_review_request'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_review_item'))
    )
    op.create_index(op.f('ix_review_item_label_version_id'), 'review_item', ['label_version_id'], unique=False)
    op.create_index(op.f('ix_review_item_review_request_id'), 'review_item', ['review_request_id'], unique=False)
    op.create_table('decision',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('review_item_id', sa.Uuid(), nullable=False),
    sa.Column('reviewer_id', sa.Uuid(), nullable=False),
    sa.Column('outcome', sa.Text(), nullable=False),
    sa.Column('comment', sa.Text(), nullable=True),
    sa.Column('signature_meaning', sa.Text(), nullable=False),
    sa.Column('reauth_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("outcome IN ('approved', 'rejected')", name=op.f('ck_decision_outcome')),
    sa.ForeignKeyConstraint(['review_item_id'], ['review_item.id'], name=op.f('fk_decision_review_item_id_review_item'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reviewer_id'], ['app_user.id'], name=op.f('fk_decision_reviewer_id_app_user'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_decision'))
    )
    op.create_index(op.f('ix_decision_review_item_id'), 'decision', ['review_item_id'], unique=False)
    op.create_table('element_source_link',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('label_element_id', sa.Uuid(), nullable=False),
    sa.Column('link_type', sa.Text(), nullable=False),
    sa.Column('product_field_id', sa.Uuid(), nullable=True),
    sa.Column('rule_version_id', sa.Uuid(), nullable=True),
    sa.Column('approved_text_id', sa.Uuid(), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.CheckConstraint("(link_type = 'product_field' AND product_field_id IS NOT NULL AND rule_version_id IS NULL AND approved_text_id IS NULL) OR (link_type = 'rule' AND rule_version_id IS NOT NULL AND product_field_id IS NULL AND approved_text_id IS NULL) OR (link_type = 'approved_text' AND approved_text_id IS NOT NULL AND product_field_id IS NULL AND rule_version_id IS NULL)", name=op.f('ck_element_source_link_one_target')),
    sa.CheckConstraint("link_type IN ('product_field', 'rule', 'approved_text')", name=op.f('ck_element_source_link_link_type')),
    sa.ForeignKeyConstraint(['approved_text_id'], ['approved_text.id'], name=op.f('fk_element_source_link_approved_text_id_approved_text'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['label_element_id'], ['label_element.id'], name=op.f('fk_element_source_link_label_element_id_label_element'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['product_field_id'], ['product_field.id'], name=op.f('fk_element_source_link_product_field_id_product_field'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['rule_version_id'], ['rule_version.id'], name=op.f('fk_element_source_link_rule_version_id_rule_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_element_source_link'))
    )
    op.create_index(op.f('ix_element_source_link_approved_text_id'), 'element_source_link', ['approved_text_id'], unique=False)
    op.create_index(op.f('ix_element_source_link_label_element_id'), 'element_source_link', ['label_element_id'], unique=False)
    op.create_index(op.f('ix_element_source_link_product_field_id'), 'element_source_link', ['product_field_id'], unique=False)
    op.create_index(op.f('ix_element_source_link_rule_version_id'), 'element_source_link', ['rule_version_id'], unique=False)
    op.create_table('finding',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('check_run_id', sa.Uuid(), nullable=False),
    sa.Column('label_element_id', sa.Uuid(), nullable=True),
    sa.Column('rule_version_id', sa.Uuid(), nullable=False),
    sa.Column('passage_id', sa.Uuid(), nullable=True),
    sa.Column('severity', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('expected', sa.Text(), nullable=False),
    sa.Column('found', sa.Text(), nullable=False),
    sa.Column('message', sa.Text(), nullable=False),
    sa.Column('suggested_fix', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default='open', nullable=False),
    sa.CheckConstraint("kind IN ('hard', 'soft')", name=op.f('ck_finding_kind')),
    sa.CheckConstraint("status IN ('open', 'accepted_fix', 'waived', 'resolved')", name=op.f('ck_finding_status')),
    sa.ForeignKeyConstraint(['check_run_id'], ['check_run.id'], name=op.f('fk_finding_check_run_id_check_run'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['label_element_id'], ['label_element.id'], name=op.f('fk_finding_label_element_id_label_element'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['passage_id'], ['rule_passage.id'], name=op.f('fk_finding_passage_id_rule_passage'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['rule_version_id'], ['rule_version.id'], name=op.f('fk_finding_rule_version_id_rule_version'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_finding'))
    )
    op.create_index(op.f('ix_finding_check_run_id'), 'finding', ['check_run_id'], unique=False)
    op.create_index(op.f('ix_finding_label_element_id'), 'finding', ['label_element_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_finding_label_element_id'), table_name='finding')
    op.drop_index(op.f('ix_finding_check_run_id'), table_name='finding')
    op.drop_table('finding')
    op.drop_index(op.f('ix_element_source_link_rule_version_id'), table_name='element_source_link')
    op.drop_index(op.f('ix_element_source_link_product_field_id'), table_name='element_source_link')
    op.drop_index(op.f('ix_element_source_link_label_element_id'), table_name='element_source_link')
    op.drop_index(op.f('ix_element_source_link_approved_text_id'), table_name='element_source_link')
    op.drop_table('element_source_link')
    op.drop_index(op.f('ix_decision_review_item_id'), table_name='decision')
    op.drop_table('decision')
    op.drop_index(op.f('ix_review_item_review_request_id'), table_name='review_item')
    op.drop_index(op.f('ix_review_item_label_version_id'), table_name='review_item')
    op.drop_table('review_item')
    op.drop_index(op.f('ix_label_element_label_version_id'), table_name='label_element')
    op.drop_table('label_element')
    op.drop_index(op.f('ix_check_run_label_version_id'), table_name='check_run')
    op.drop_table('check_run')
    op.drop_index(op.f('ix_label_version_label_id'), table_name='label_version')
    op.drop_table('label_version')
    op.drop_index(op.f('ix_impact_item_label_id'), table_name='impact_item')
    op.drop_index(op.f('ix_impact_item_change_event_id'), table_name='impact_item')
    op.drop_table('impact_item')
    op.drop_index(op.f('ix_rule_passage_rule_version_id'), table_name='rule_passage')
    op.drop_index('ix_rule_passage_embedding', table_name='rule_passage', postgresql_using='hnsw', postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.drop_table('rule_passage')
    op.drop_index(op.f('ix_release_package_review_request_id'), table_name='release_package')
    op.drop_table('release_package')
    op.drop_index(op.f('ix_llm_call_log_audit_event_id'), table_name='llm_call_log')
    op.drop_table('llm_call_log')
    op.drop_table('label')
    op.drop_index(op.f('ix_variant_product_id'), table_name='variant')
    op.drop_table('variant')
    op.drop_table('terminology')
    op.drop_index('ix_rule_version_effective', table_name='rule_version')
    op.drop_table('rule_version')
    op.drop_index(op.f('ix_review_request_change_event_id'), table_name='review_request')
    op.drop_table('review_request')
    op.drop_index('uq_product_field_current', table_name='product_field', postgresql_where=sa.text('valid_to IS NULL'))
    op.drop_index(op.f('ix_product_field_product_id'), table_name='product_field')
    op.drop_table('product_field')
    op.drop_index('ix_audit_event_occurred_at', table_name='audit_event')
    op.drop_index('ix_audit_event_object', table_name='audit_event')
    op.drop_table('audit_event')
    op.drop_index(op.f('ix_approved_text_source_text_id'), table_name='approved_text')
    op.drop_table('approved_text')
    op.drop_table('rule')
    op.drop_table('product')
    op.drop_table('market')
    op.drop_table('language')
    op.drop_table('change_event')
    op.drop_table('app_user')
