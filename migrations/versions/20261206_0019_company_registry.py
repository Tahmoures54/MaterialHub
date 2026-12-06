"""Add a unique registry for tenant registration names.

Revision ID: 20261206_0019
Revises: 20261017_0018
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0019"
down_revision = "20261017_0018"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "company_registry",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_name", sa.String(length=100), nullable=False),
        sa.Column("normalized_name", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("normalized_name", name="uq_company_registry_normalized_name"),
    )
    op.create_index(
        "ix_company_registry_normalized_name",
        "company_registry",
        ["normalized_name"],
        unique=True,
    )
    # Preserve all existing tenants and prevent their names from being claimed
    # by a new public registration. Group case/whitespace variants safely.
    op.execute(
        """
        INSERT INTO company_registry (company_name, normalized_name)
        SELECT MIN(company_name), LOWER(TRIM(company_name))
        FROM "user"
        WHERE company_name IS NOT NULL AND TRIM(company_name) <> ''
        GROUP BY LOWER(TRIM(company_name))
        ON CONFLICT (normalized_name) DO NOTHING
        """
    )


def downgrade():
    op.drop_index("ix_company_registry_normalized_name", table_name="company_registry")
    op.drop_table("company_registry")
