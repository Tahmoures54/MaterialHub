"""Separate tenant administrators from platform administrators.

Revision ID: 20261206_0021
Revises: 20261206_0020
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0021"
down_revision = "20261206_0020"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "user",
        sa.Column(
            "is_company_admin",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "company_registry",
        sa.Column("admin_user_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_company_registry_admin_user",
        "company_registry",
        "user",
        ["admin_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "uq_company_registry_admin_user",
        "company_registry",
        ["admin_user_id"],
        unique=True,
    )

    # Preserve existing tenants: designate the earliest registered account
    # belonging to each tenant as its initial Company Admin.
    op.create_table(
        "company_admin_audit_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("previous_admin_user_id", sa.Integer(), nullable=True),
        sa.Column("new_admin_user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["company_registry.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_admin_user_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["new_admin_user_id"], ["user.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_company_admin_audit_event_company_id", "company_admin_audit_event", ["company_id"])

    op.create_table(
        "company_deletion_request",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("company_name", sa.String(length=100), nullable=False),
        sa.Column("requested_by_user_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["company_registry.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["user.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_company_deletion_request_company_id", "company_deletion_request", ["company_id"])
    op.create_index("ix_company_deletion_request_status", "company_deletion_request", ["status"])

    op.execute(
        """
        UPDATE company_registry AS company
        SET admin_user_id = (
            SELECT tenant_user.id
            FROM "user" AS tenant_user
            WHERE tenant_user.company_id = company.id
            ORDER BY tenant_user.id ASC
            LIMIT 1
        )
        WHERE EXISTS (
            SELECT 1 FROM "user" AS tenant_user
            WHERE tenant_user.company_id = company.id
        )
        """
    )
    op.execute(
        """
        UPDATE "user"
        SET is_company_admin = TRUE
        WHERE id IN (
            SELECT admin_user_id
            FROM company_registry
            WHERE admin_user_id IS NOT NULL
        )
        """
    )


def downgrade():
    op.drop_index("ix_company_admin_audit_event_company_id", table_name="company_admin_audit_event")
    op.drop_table("company_admin_audit_event")
    op.drop_index("ix_company_deletion_request_status", table_name="company_deletion_request")
    op.drop_index("ix_company_deletion_request_company_id", table_name="company_deletion_request")
    op.drop_table("company_deletion_request")
    op.drop_index("uq_company_registry_admin_user", table_name="company_registry")
    op.drop_constraint(
        "fk_company_registry_admin_user",
        "company_registry",
        type_="foreignkey",
    )
    op.drop_column("company_registry", "admin_user_id")
    op.drop_column("user", "is_company_admin")
