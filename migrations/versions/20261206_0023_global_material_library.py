"""Add a platform reference library and tenant import provenance.

Revision ID: 20261206_0023
Revises: 20261206_0022
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0023"
down_revision = "20261206_0022"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "global_material_library",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("global_code", sa.String(length=50), nullable=False),
        sa.Column("family_code", sa.String(length=20), nullable=False),
        sa.Column("material_name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(length=20), nullable=False, server_default="EA"),
        sa.Column("material_group", sa.String(length=100), nullable=True),
        sa.Column("discipline", sa.String(length=50), nullable=True),
        sa.Column("unspsc_code", sa.String(length=20), nullable=True),
        sa.Column("eclass_code", sa.String(length=50), nullable=True),
        sa.Column("etim_class", sa.String(length=50), nullable=True),
        sa.Column("standard", sa.String(length=100), nullable=True),
        sa.Column("grade", sa.String(length=100), nullable=True),
        sa.Column("size", sa.String(length=50), nullable=True),
        sa.Column("schedule", sa.String(length=50), nullable=True),
        sa.Column("manufacturer", sa.String(length=150), nullable=True),
        sa.Column("manufacturer_part_no", sa.String(length=100), nullable=True),
        sa.Column("supplier_material_no", sa.String(length=100), nullable=True),
        sa.Column("revision", sa.String(length=30), nullable=True),
        sa.Column("certificate_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("inspection_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("lot_control", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("heat_control", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("serial_control", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("quarantine_allowed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("project_peg_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("lifecycle_status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("attributes", sa.Text(), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="published"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("global_code", name="uq_global_material_code"),
        sa.UniqueConstraint("fingerprint", name="uq_global_material_fingerprint"),
    )
    for name, columns in (
        ("ix_global_material_library_global_code", ["global_code"]),
        ("ix_global_material_library_family_code", ["family_code"]),
        ("ix_global_material_library_material_name", ["material_name"]),
        ("ix_global_material_library_status", ["status"]),
    ):
        op.create_index(name, "global_material_library", columns)
    op.add_column(
        "material_master",
        sa.Column("source_global_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_material_master_source_global",
        "material_master",
        "global_material_library",
        ["source_global_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_material_master_source_global_id", "material_master", ["source_global_id"])


def downgrade():
    op.drop_index("ix_material_master_source_global_id", table_name="material_master")
    op.drop_constraint("fk_material_master_source_global", "material_master", type_="foreignkey")
    op.drop_column("material_master", "source_global_id")
    op.drop_table("global_material_library")
