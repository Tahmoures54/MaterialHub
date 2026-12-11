"""Backfill company_id on child line tables and add NOT NULL constraint.

Resolves [LOW-3] from tenant-isolation audit (issue #48).

Migration 20261206_0020 already added the company_id column to the four
child "line" tables (purchase_order_item, packing_list_line,
goods_receipt_line, osd_report_line) and backfilled it from each parent
header. The application code at the time, however, did not stamp
company_id on new rows created via the production endpoints. Rows
created between 20261206_0020 and the application-level fix (this
change set) therefore accumulated NULL company_id values on these
child tables.

This migration is idempotent and safe to re-run:
  1. Re-run the parent.company_id backfill for any remaining NULL rows.
  2. Verify zero rows still have NULL company_id (fail closed otherwise).
  3. Alter the column to NOT NULL so the database enforces the invariant
     going forward, independent of the application code.

The application code change (stamping company_id=current_user.company_id
on every child-row constructor) is in the same release as this migration,
so once both are deployed no new NULL rows can be created.

Revision ID: 20261210_0025
Revises: 20261209_0024
"""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0025"
down_revision = "20261209_0024"
branch_labels = None
depends_on = None


# (child_table, parent_table, parent_fk_column)
CHILD_TENANT_TABLES = (
    ("purchase_order_item", "purchase_order", "purchase_order_id"),
    ("packing_list_line", "packing_list", "packing_list_id"),
    ("goods_receipt_line", "goods_receipt", "goods_receipt_id"),
    ("osd_report_line", "osd_report", "osd_report_id"),
)


def upgrade():
    # 1. Backfill any NULL company_id rows from the parent header.
    #    This is the same UPDATE statement that 20261206_0020 ran; it is
    #    idempotent and only touches rows where company_id IS NULL.
    for table, parent_table, parent_column in CHILD_TENANT_TABLES:
        op.execute(
            """
            UPDATE "{table}" AS child
            SET company_id = parent.company_id
            FROM "{parent_table}" AS parent
            WHERE child.company_id IS NULL
              AND child."{parent_column}" = parent.id
              AND parent.company_id IS NOT NULL
            """.format(table=table, parent_table=parent_table, parent_column=parent_column)
        )

    # 2. Fail the deployment rather than silently leave tenant records
    #    detached from the stable tenant identity. If this fires, the
    #    team must resolve the orphan rows manually (typically by
    #    creating the missing CompanyRegistry row for the parent's
    #    company_name and re-running this migration).
    for table, parent_table, parent_column in CHILD_TENANT_TABLES:
        result = op.get_bind().execute(
            sa.text(
                'SELECT count(*) FROM "{table}" AS child '
                'WHERE child."{parent_column}" IS NOT NULL AND child.company_id IS NULL'
                .format(table=table, parent_column=parent_column)
            )
        ).scalar_one()
        if result:
            raise RuntimeError(
                "Tenant identity backfill incomplete for child table {}: "
                "{} rows still have NULL company_id after parent backfill. "
                "Resolve the orphan rows before re-running this migration."
                .format(table, result)
            )

    # 3. Enforce NOT NULL at the database level. The application code
    #    in this release stamps company_id=current_user.company_id on
    #    every child-row constructor, so no new NULL rows can be created
    #    once both changes are deployed.
    for table, _parent_table, _parent_column in CHILD_TENANT_TABLES:
        op.alter_column(
            table,
            "company_id",
            existing_type=sa.Integer(),
            nullable=False,
        )


def downgrade():
    # Revert the NOT NULL constraint. Existing rows are not touched.
    for table, _parent_table, _parent_column in reversed(CHILD_TENANT_TABLES):
        op.alter_column(
            table,
            "company_id",
            existing_type=sa.Integer(),
            nullable=True,
        )
