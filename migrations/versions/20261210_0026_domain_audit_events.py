"""Create immutable tenant-scoped domain audit events after child tenant backfill.

Revision ID: 20261210_0026
Revises: 20261210_0025
"""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0026"
down_revision = "20261210_0025"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "domain_audit_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_registry.id", ondelete="SET NULL"), nullable=True),
        sa.Column("company_name", sa.String(length=100), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("before_data", sa.Text(), nullable=True),
        sa.Column("after_data", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_domain_audit_event_company_id", "domain_audit_event", ["company_id"])
    op.create_index("ix_domain_audit_event_company_name", "domain_audit_event", ["company_name"])
    op.create_index("ix_domain_audit_event_actor_user_id", "domain_audit_event", ["actor_user_id"])
    op.create_index("ix_domain_audit_event_action", "domain_audit_event", ["action"])
    op.create_index("ix_domain_audit_event_created_at", "domain_audit_event", ["created_at"])
    op.create_index("ix_domain_audit_company_created", "domain_audit_event", ["company_id", "created_at"])
    op.create_index("ix_domain_audit_entity", "domain_audit_event", ["entity_type", "entity_id"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Permit only FK-driven SET NULL updates; all business/audit payload
        # columns remain immutable. DELETE is always rejected.
        op.execute("""
            CREATE FUNCTION prevent_domain_audit_mutation() RETURNS trigger AS $$
            BEGIN
                IF TG_OP = 'UPDATE'
                   AND (NEW.company_id IS NOT DISTINCT FROM OLD.company_id
                        OR (OLD.company_id IS NOT NULL AND NEW.company_id IS NULL))
                   AND (NEW.actor_user_id IS NOT DISTINCT FROM OLD.actor_user_id
                        OR (OLD.actor_user_id IS NOT NULL AND NEW.actor_user_id IS NULL))
                   AND (NEW.id, NEW.company_name, NEW.entity_type, NEW.entity_id,
                        NEW.action, NEW.before_data, NEW.after_data, NEW.created_at)
                       IS NOT DISTINCT FROM
                       (OLD.id, OLD.company_name, OLD.entity_type, OLD.entity_id,
                        OLD.action, OLD.before_data, OLD.after_data, OLD.created_at)
                THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'domain_audit_event is append-only';
            END;
            $$ LANGUAGE plpgsql
        """)
        op.execute("""
            CREATE TRIGGER trg_domain_audit_append_only
            BEFORE UPDATE OR DELETE ON domain_audit_event
            FOR EACH ROW EXECUTE FUNCTION prevent_domain_audit_mutation()
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_domain_audit_append_only ON domain_audit_event")
        op.execute("DROP FUNCTION IF EXISTS prevent_domain_audit_mutation()")
    op.drop_index("ix_domain_audit_entity", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_company_created", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_event_created_at", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_event_action", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_event_actor_user_id", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_event_company_name", table_name="domain_audit_event")
    op.drop_index("ix_domain_audit_event_company_id", table_name="domain_audit_event")
    op.drop_table("domain_audit_event")
