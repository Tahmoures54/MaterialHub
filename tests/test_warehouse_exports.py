"""Streaming warehouse export security and tenant-filter tests."""
import csv
import io
from datetime import date

from extensions import db
from models import AccessLevel, MaterialMaster, WarehouseInventory, WorkflowStatus
from tests.test_app_integration import _persist_user, _authenticate_session


def test_csv_cell_neutralizes_spreadsheet_formulas():
    from blueprints.warehouse import _safe_csv_cell

    assert _safe_csv_cell("=HYPERLINK(\"https://example.invalid\",\"open\")").startswith("'=")
    assert _safe_csv_cell("  +SUM(1,2)").startswith("'")
    assert _safe_csv_cell("@SUM(1,2)").startswith("'")
    assert _safe_csv_cell(12.5) == 12.5
    assert _safe_csv_cell("PIPE-001") == "PIPE-001"


def test_streaming_inventory_exports_keep_tenant_project_and_warehouse_filters(client, app):
    first = _persist_user(app, "warehouse-export-a@example.com", AccessLevel.warehouse, "Warehouse Export EPC A")
    second = _persist_user(app, "warehouse-export-b@example.com", AccessLevel.warehouse, "Warehouse Export EPC B")
    with app.app_context():
        material_a = MaterialMaster(
            material_code="WH-EXPORT-A", family_code="PIP",
            material_name="Export Pipe A", description="Tenant A export material",
            unit="EA", discipline="Piping", fingerprint="d" * 64,
            company_name=first.company_name, company_id=first.company_id,
            created_by=first.id, status="active", lifecycle_status="active",
            inspection_required=True,
        )
        material_b = MaterialMaster(
            material_code="WH-EXPORT-B", family_code="PIP",
            material_name="Export Pipe B", description="Tenant B export material",
            unit="EA", discipline="Piping", fingerprint="e" * 64,
            company_name=second.company_name, company_id=second.company_id,
            created_by=second.id, status="active", lifecycle_status="active",
            inspection_required=True,
        )
        db.session.add_all([material_a, material_b])
        db.session.flush()
        db.session.add_all([
            WarehouseInventory(
                warehouse_id="WH-A001", delivery_id="DLV-A001",
                material_id=material_a.id, item_code='=HYPERLINK("https://example.invalid","open")',
                material_description="Pipe", received_qty=5, available_qty=5,
                quarantine_qty=0, unit="EA", receipt_date=date.today(),
                project_no="PRJ-A", workflow_status=WorkflowStatus.warehouse,
                company_name=first.company_name, company_id=first.company_id, user_id=first.id,
            ),
            WarehouseInventory(
                warehouse_id="WH-B001", delivery_id="DLV-B001",
                material_id=material_b.id, item_code="PIPE-OTHER", material_description="Other Pipe",
                received_qty=7, available_qty=7, quarantine_qty=0,
                unit="EA", receipt_date=date.today(), project_no="PRJ-B",
                workflow_status=WorkflowStatus.warehouse,
                company_name=second.company_name, company_id=second.company_id, user_id=second.id,
            ),
        ])
        db.session.commit()

    _authenticate_session(client, first)
    query = "?warehouse_id=WH-A001&project_no=PRJ-A"
    json_response = client.get("/warehouse/api/inventory" + query)
    assert json_response.status_code == 200
    rows = json_response.get_json()
    assert len(rows) == 1
    assert rows[0]["item_code"].startswith("=HYPERLINK")
    csv_response = client.get("/warehouse/api/export_csv" + query)
    assert csv_response.status_code == 200
    parsed = list(csv.reader(io.StringIO(csv_response.get_data(as_text=True))))
    assert len(parsed) == 2
    assert parsed[1][2].startswith("'=HYPERLINK")
    assert "PIPE-OTHER" not in csv_response.get_data(as_text=True)
