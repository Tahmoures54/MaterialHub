"""Add stable company IDs to every tenant-owned table.

Revision ID: 20261206_0020
Revises: 20261206_0019
"""
from alembic import op
import sqlalchemy as sa

revision = "20261206_0020"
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

CHILD_TENANT_TABLES = (
    ("purchase_order_item", "purchase_order", "purchase_order_id"),
    ("packing_list_line", "packing_list", "packing_list_id"),
    ("goods_receipt_line", "goods_receipt", "goods_receipt_id"),
    ("osd_report_line", "osd_report", "osd_report_id"),
    ("rfq_supplier", "rfq", "rfq_id"),
    ("three_way_match", "purchase_order", "po_id"),
)


def _normalized_name(column):
    return "LOWER(regexp_replace(BTRIM({}), '[[:space:]]+', ' ', 'g'))".format(column)


def upgrade():
    # Never collapse two historically distinct company labels into one tenant.
    # A normalized-name collision must be resolved explicitly before rollout.
    sources = " UNION ALL ".join(
        'SELECT company_name FROM "{}" WHERE company_name IS NOT NULL AND BTRIM(company_name) <> \'\''
        .format(table)
        for table in TENANT_TABLES
    )
    collision = op.get_bind().execute(
        sa.text(
            "SELECT normalized_name FROM ("
            "SELECT LOWER(regexp_replace(BTRIM(company_name), '[[:space:]]+', ' ', 'g')) "
            "AS normalized_name, COUNT(DISTINCT company_name) AS label_count "
            "FROM ({}) AS tenant_labels GROUP BY normalized_name"
            ") AS collisions WHERE label_count > 1 LIMIT 1".format(sources)
        )
    ).scalar_one_or_none()
    if collision:
        raise RuntimeError(
            "Ambiguous legacy company names normalize to the same identity; "
            "resolve the company-name collision before applying company_id migration."
        )

    # Keep company_name during this compatibility release. The new immutable
    # foreign key is populated before application code begins preferring it.
    for table in TENANT_TABLES:
        op.add_column(table, sa.Column("company_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_{}_company_id_company_registry".format(table),
            table,
            "company_registry",
            ["company_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(
            "ix_{}_company_id".format(table),
            table,
            ["company_id"],
            unique=False,
        )

    for table, parent_table, parent_column in CHILD_TENANT_TABLES:
        op.add_column(table, sa.Column("company_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_{}_company_id_company_registry".format(table),
            table,
            "company_registry",
            ["company_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        op.create_index(
            "ix_{}_company_id".format(table),
            table,
            ["company_id"],
            unique=False,
        )

    # Registry revision 0019 seeded from users. Include any historical
    # business-only tenant labels as well, without touching business rows.
    for table in TENANT_TABLES:
        normalized = _normalized_name("company_name")
        op.execute(
            """
            INSERT INTO company_registry (company_name, normalized_name)
            SELECT MIN(company_name), {normalized}
            FROM "{table}"
            WHERE company_name IS NOT NULL AND BTRIM(company_name) <> ''
            GROUP BY {normalized}
            ON CONFLICT (normalized_name) DO NOTHING
            """.format(table=table, normalized=normalized)
        )

    # Backfill every existing row from the canonical normalized registry key.
    for table in TENANT_TABLES:
        op.execute(
            """
            UPDATE "{table}" AS tenant_row
            SET company_id = company.id
            FROM company_registry AS company
            WHERE tenant_row.company_id IS NULL
              AND tenant_row.company_name IS NOT NULL
              AND BTRIM(tenant_row.company_name) <> ''
              AND {tenant_name} = company.normalized_name
            """.format(
                table=table,
                tenant_name=_normalized_name("tenant_row.company_name"),
            )
        )

    # Child rows inherit the identity from their owning document header.
    for table, parent_table, parent_column in CHILD_TENANT_TABLES:
        op.execute(
            """
            UPDATE "{table}" AS child
            SET company_id = parent.company_id
            FROM "{parent_table}" AS parent
            WHERE child.company_id IS NULL
              AND child."{parent_column}" = parent.id
            """.format(table=table, parent_table=parent_table, parent_column=parent_column)
        )

    # Fail the deployment rather than silently leave named tenant records
    # detached from the stable tenant identity.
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
                "Tenant identity backfill incomplete for child table {}: {} rows".format(table, result)
            )

    for table in TENANT_TABLES:
        result = op.get_bind().execute(
            sa.text(
                'SELECT count(*) FROM "{}" '
                "WHERE company_name IS NOT NULL AND BTRIM(company_name) <> '' "
                "AND company_id IS NULL".format(table)
            )
        ).scalar_one()
        if result:
            raise RuntimeError(
                "Tenant identity backfill incomplete for {}: {} rows".format(table, result)
            )


def downgrade():
    # Downgrade is schema-only and preserves all legacy company_name data.
    for table, parent_table, parent_column in reversed(CHILD_TENANT_TABLES):
        op.drop_index("ix_{}_company_id".format(table), table_name=table)
        op.drop_constraint(
            "fk_{}_company_id_company_registry".format(table),
            table,
            type_="foreignkey",
        )
        op.drop_column(table, "company_id")
    for table in reversed(TENANT_TABLES):
        op.drop_index("ix_{}_company_id".format(table), table_name=table)
        op.drop_constraint(
            "fk_{}_company_id_company_registry".format(table),
            table,
            type_="foreignkey",
        )
        op.drop_column(table, "company_id")
