"""Persist organization type independently from administrator workspace roles.

Revision ID: 20261206_0022
Revises: 20261206_0021
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0022"
down_revision = "20261206_0021"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "company_registry",
        sa.Column(
            "company_type",
            sa.String(length=30),
            nullable=False,
            server_default="execution_company",
        ),
    )

    # Preserve existing supplier tenants by inspecting their current tenant
    # administrator's legacy operational access level. All other tenants are
    # treated as execution companies, which is the historical default.
    op.execute(
        """
        UPDATE company_registry AS company
        SET company_type = CASE
            WHEN EXISTS (
                SELECT 1
                FROM "user" AS tenant_admin
                WHERE tenant_admin.id = company.admin_user_id
                  AND tenant_admin.access_level = 'supplier'
            ) THEN 'supplier'
            ELSE 'execution_company'
        END
        """
    )


def downgrade():
    op.drop_column("company_registry", "company_type")
