"""Add stable company_id foreign keys to tenant-owned records.

This is an additive migration. Existing company_name values and business
records are preserved. Registry rows are first backfilled from every
company-scoped table (not only users), then company_id is populated.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261207_0020"
down_revision = "20261206_0019"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "project",
    "document_sequence",
    "material_requisition",
    "material_master",
    "supplier_material",
    "purchase_order",
    "quality_control",
    "delivery",
    "packing_list",
    "goods_receipt",
    "osd_report",
    "warehouse_inventory",
    "warehouse_transaction",
    "approval",
    "tender",
    "bid",
    "user",
    "report_share",
    "material_request",
    "material_trace",
    "material_document",
    "supplier_score",
    "rfq",
    "material_receipt",
    "supplier_invoice",
    "material_price_history",
    "schedule_risk",
)


def _existing_tenant_tables(bind):
    inspector = sa.inspect(bind)
    available = set(inspector.get_table_names())
    result = []
    for table in TENANT_TABLES:
        if table not in available:
            continue
        columns = {column["name"] for column in inspector.get_columns(table)}
        if "company_name" in columns:
            result.append(table)
    return result


def upgrade():
    bind = op.get_bind()
    tables = _existing_tenant_tables(bind)

    # Preserve tenants represented by historical operational records even
    # when their user row was removed or imported separately.
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        op.execute(
            sa.text(
                f"""
                INSERT INTO company_registry (company_name, normalized_name)
                SELECT MIN(company_name),
                       LOWER(regexp_replace(BTRIM(company_name), '[[:space:]]+', ' ', 'g'))
                FROM {quoted}
                WHERE company_name IS NOT NULL AND BTRIM(company_name) <> ''
                GROUP BY LOWER(regexp_replace(BTRIM(company_name), '[[:space:]]+', ' ', 'g'))
                ON CONFLICT (normalized_name) DO NOTHING
                """
            )
        )

    for table in tables:
        op.add_column(
            table,
            sa.Column("company_id", sa.Integer(), nullable=True),
        )
        op.create_foreign_key(
            f"fk_{table}_company_registry",
            table,
            "company_registry",
            ["company_id"],
            ["id"],
        )
        op.create_index(
            f"ix_{table}_company_id",
            table,
            ["company_id"],
            unique=False,
        )
        quoted = '"' + table.replace('"', '""') + '"'
        op.execute(
            sa.text(
                f"""
                UPDATE {quoted} AS tenant_row
                SET company_id = registry.id
                FROM company_registry AS registry
                WHERE tenant_row.company_id IS NULL
                  AND tenant_row.company_name IS NOT NULL
                  AND registry.normalized_name =
                      LOWER(regexp_replace(BTRIM(tenant_row.company_name), '[[:space:]]+', ' ', 'g'))
                """
            )
        )

    # Fail the release if any mandatory tenant-owned row cannot be assigned.
    # Nullable intelligence metadata remains nullable by design.
    unresolved = []
    inspector = sa.inspect(bind)
    for table in tables:
        company_column = next(
            (column for column in inspector.get_columns(table) if column["name"] == "company_name"),
            None,
        )
        if company_column and not company_column["nullable"]:
            quoted = '"' + table.replace('"', '""') + '"'
            count = bind.execute(
                sa.text(f"SELECT COUNT(*) FROM {quoted} WHERE company_id IS NULL")
            ).scalar_one()
            if count:
                unresolved.append(f"{table}={count}")
    if unresolved:
        raise RuntimeError(
            "Cannot assign company_id to existing tenant records: " + ", ".join(unresolved)
        )


def downgrade():
    bind = op.get_bind()
    tables = _existing_tenant_tables(bind)
    for table in reversed(tables):
        inspector = sa.inspect(bind)
        columns = {column["name"] for column in inspector.get_columns(table)}
        if "company_id" not in columns:
            continue
        op.drop_index(f"ix_{table}_company_id", table_name=table)
        op.drop_constraint(f"fk_{table}_company_registry", table, type_="foreignkey")
        op.drop_column(table, "company_id")
