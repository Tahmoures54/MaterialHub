"""Add pre-purchase quality review controls to material requisitions.

Revision ID: 20261209_0024
Revises: 20261206_0023
"""
from alembic import op
import sqlalchemy as sa

revision = "20261209_0024"
down_revision = "20261206_0023"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("material_requisition", sa.Column("quality_status", sa.String(length=20), nullable=False, server_default="not_required"))
    op.add_column("material_requisition", sa.Column("quality_requirements", sa.Text(), nullable=True))
    op.add_column("material_requisition", sa.Column("quality_reviewed_by", sa.Integer(), nullable=True))
    op.add_column("material_requisition", sa.Column("quality_reviewed_at", sa.DateTime(), nullable=True))
    op.add_column("material_requisition", sa.Column("quality_review_notes", sa.Text(), nullable=True))
    op.create_foreign_key("fk_mr_quality_reviewed_by_user", "material_requisition", "user", ["quality_reviewed_by"], ["id"], ondelete="SET NULL")
    op.create_index("ix_material_requisition_quality_status", "material_requisition", ["quality_status"])


def downgrade():
    op.drop_index("ix_material_requisition_quality_status", table_name="material_requisition")
    op.drop_constraint("fk_mr_quality_reviewed_by_user", "material_requisition", type_="foreignkey")
    op.drop_column("material_requisition", "quality_review_notes")
    op.drop_column("material_requisition", "quality_reviewed_at")
    op.drop_column("material_requisition", "quality_reviewed_by")
    op.drop_column("material_requisition", "quality_requirements")
    op.drop_column("material_requisition", "quality_status")
