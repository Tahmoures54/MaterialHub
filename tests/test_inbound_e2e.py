"""End-to-end inbound material workflow regression.

MR -> PO -> Delivery -> Packing List -> Goods Receipt -> QC -> Warehouse.
This test intentionally uses the public application APIs for PL/GR/QC and
asserts the persisted inventory state and OS&D generation.
"""
from datetime import date
import hashlib
import os

from itsdangerous import URLSafeTimedSerializer

from extensions import db
from models import (
    AccessLevel, Delivery, DeliveryStatus, InspectionStatus, MaterialMaster,
    MaterialRequisition, Project, PurchaseOrder, PurchaseOrderItem,
    PurchaseOrderStatus, User, ApprovalStatus, WarehouseInventory,
    PackingList, GoodsReceipt, OSDReport, DomainAuditEvent,
)
from tests.test_app_integration import _persist_user, _authenticate_session


def _csrf(client, app):
    """Create a signed CSRF token bound to the test client's session.

    Flask-WTF stores a raw token in the session and signs that value for the
    request token. Seeding the same session explicitly avoids relying on a
    request context that ends before the subsequent API call.
    """
    field_name = app.config.get("WTF_CSRF_FIELD_NAME", "csrf_token")
    secret_key = app.config.get("WTF_CSRF_SECRET_KEY") or app.secret_key
    raw_token = hashlib.sha1(os.urandom(64)).hexdigest()
    with client.session_transaction() as session:
        session[field_name] = raw_token
    serializer = URLSafeTimedSerializer(secret_key, salt="wtf-csrf-token")
    return serializer.dumps(raw_token)


def test_full_mr_po_delivery_pl_grn_qc_warehouse_flow(client, app):
    company = "Inbound E2E EPC"
    engineer = _persist_user(app, "flow-engineer@example.com", AccessLevel.engineering, company)
    buyer = _persist_user(app, "flow-buyer@example.com", AccessLevel.purchase, company)
    delivery_user = _persist_user(app, "flow-delivery@example.com", AccessLevel.delivery, company)
    warehouse = _persist_user(app, "flow-warehouse@example.com", AccessLevel.warehouse, company)
    quality = _persist_user(app, "flow-quality@example.com", AccessLevel.quality, company)
    supplier = _persist_user(app, "flow-supplier@example.com", AccessLevel.supplier, company)

    with app.app_context():
        project = Project(project_no="FLOW-001", project_name="Inbound E2E Project", company_name=company)
        db.session.add(project)
        db.session.flush()

        material = MaterialMaster(
            material_code="FLOW-PIPE",
            family_code="PIP",
            material_name="Carbon Steel Pipe",
            description="12 inch carbon steel pipe",
            unit="EA",
            discipline="Piping",
            fingerprint=(f"test:{company}:FLOW-PIPE").encode().hex().ljust(64, "0")[:64],
            company_name=company,
            created_by=engineer.id,
            status="active",
            lifecycle_status="active",
            inspection_required=True,
            lot_control=True,
            heat_control=True,
        )
        db.session.add(material)
        db.session.flush()

        mr = MaterialRequisition.from_dict({
            "mr_no": "MR-9001",
            "material_id": material.id,
            "item_code": material.material_code,
            "material_description": material.description,
            "quantity": 10,
            "project_no": project.project_no,
            "discipline": "Piping",
            "status": "approved",
        }, company, engineer.id)
        mr.status = ApprovalStatus.approved
        db.session.add(mr)
        db.session.flush()

        po = PurchaseOrder(
            order_no="PO-9001",
            project_id=project.id,
            user_id=buyer.id,
            supplier_id=supplier.id,
            total_price=10000,
            status=PurchaseOrderStatus.issued,
            company_name=company,
        )
        db.session.add(po)
        db.session.flush()

        item = PurchaseOrderItem(
            company_id=buyer.company_id,
            purchase_order_id=po.id,
            material_requisition_id=mr.id,
            material_id=material.id,
            quantity=10,
            unit_price=1000,
        )
        db.session.add(item)

        delivery = Delivery(
            order_id=po.id,
            material_id=material.id,
            user_id=delivery_user.id,
            delivery_id="DLV-0001",
            status=DeliveryStatus.delivered,
            delivered_date=date.today(),
            company_name=company,
        )
        db.session.add(delivery)
        db.session.commit()
        delivery_id, material_id = delivery.id, material.id
        project_no = project.project_no

    _authenticate_session(client, buyer)
    csrf = _csrf(client, app)
    pl_response = client.post("/warehouse/api/packing-lists", json={
        "csrf_token": csrf,
        "delivery_id": delivery_id,
        "packing_list_no": "PL-FLOW-0001",
        "packing_list_date": date.today().isoformat(),
        "vehicle_no": "TRK-E2E",
        "package_count": 2,
        "lines": [{
            "material_id": material_id,
            "quantity": 10,
            "package_no": "PKG-01",
            "lot_no": "LOT-E2E-01",
            "heat_no": "HEAT-E2E-01",
        }],
    })
    assert pl_response.status_code == 201, pl_response.get_json()
    pl_payload = pl_response.get_json()
    pl_id = pl_payload["id"]
    pl_line_id = pl_payload["lines"][0]["id"]
    assert pl_payload["packing_list_no"] == "PL-FLOW-0001"

    _authenticate_session(client, warehouse)
    csrf = _csrf(client, app)
    gr_response = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-FLOW-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 8,
            "storage_location_id": "RACK-A01",
        }],
    })
    assert gr_response.status_code == 201, gr_response.get_json()
    gr_payload = gr_response.get_json()
    receipt = gr_payload["receipt"]
    assert receipt["packing_list_id"] == pl_id
    assert receipt["lines"][0]["expected_qty"] == 10
    assert receipt["lines"][0]["received_qty"] == 8
    assert receipt["lines"][0]["variance_qty"] == -2
    assert receipt["lines"][0]["inspection_status"] == "pending"
    assert gr_payload["osd"] is not None
    assert gr_payload["osd"]["status"] == "open"

    # Retrying the exact same POST must return the original receipt, not post stock twice.
    retry = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-FLOW-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 8,
            "storage_location_id": "RACK-A01",
        }],
    })
    assert retry.status_code == 200, retry.get_json()
    assert retry.get_json()["idempotent_replay"] is True
    assert retry.get_json()["receipt"]["id"] == receipt["id"]

    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 0
        assert inventory.quarantine_qty == 8
        assert GoodsReceipt.query.filter_by(id=receipt["id"], company_name=company).one()
        assert OSDReport.query.filter_by(goods_receipt_id=receipt["id"], company_name=company).count() == 1

    _authenticate_session(client, quality)
    csrf = _csrf(client, app)
    qc_response = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed", "remarks": "E2E accepted"},
    )
    assert qc_response.status_code == 200, qc_response.get_json()
    qc_payload = qc_response.get_json()
    assert qc_payload["quality_control"]["status"] == "passed"
    assert qc_payload["receipt_line"]["inspection_status"] == "passed"
    assert qc_payload["inventory"]["quarantine_qty"] == 0
    assert qc_payload["inventory"]["available_qty"] == 8

    # A second pass must not release the same stock twice.
    csrf = _csrf(client, app)
    repeat = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed"},
    )
    assert repeat.status_code == 200, repeat.get_json()
    assert repeat.get_json()["inventory"]["available_qty"] == 8
    assert repeat.get_json()["inventory"]["quarantine_qty"] == 0

    # A later failed re-inspection must revoke the previous release and quarantine stock again.
    csrf = _csrf(client, app)
    failed_again = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "failed", "remarks": "Re-inspection failed"},
    )
    assert failed_again.status_code == 200, failed_again.get_json()
    assert failed_again.get_json()["inventory"]["available_qty"] == 0
    assert failed_again.get_json()["inventory"]["quarantine_qty"] == 8

    _authenticate_session(client, quality)
    csrf = _csrf(client, app)
    restored = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed", "remarks": "Re-inspection accepted"},
    )
    assert restored.status_code == 200, restored.get_json()
    assert restored.get_json()["inventory"]["available_qty"] == 8
    assert restored.get_json()["inventory"]["quarantine_qty"] == 0

    _authenticate_session(client, warehouse)
    assert client.get("/warehouse/api/inventory", buffered=True).status_code == 200
    assert client.get("/warehouse/api/transactions").status_code == 200
    assert client.get(f"/warehouse/api/goods-receipts/{receipt['id']}").status_code == 200
    assert client.get(f"/warehouse/api/osd-reports/{gr_payload['osd']['id']}").status_code == 200
    # Reconciliation must expose the complete inbound quantity chain.
    reconciliation = client.get("/reports/reconciliation")
    assert reconciliation.status_code == 200
    body = reconciliation.get_data(as_text=True)
    assert "Material Reconciliation" in body
    assert "MR → PO → Delivery → Packing List → GRN → QC → Warehouse" in body
    assert "MR Qty" in body and "QC Passed" in body and "WH Quarantine" in body

    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 8
        assert inventory.quarantine_qty == 0

        tx = __import__("models").WarehouseTransaction.query.filter_by(
            company_name=company, receipt_line_id=receipt["lines"][0]["id"]
        ).one()
        assert tx.quantity == 8
        assert tx.packing_list_id == pl_id
        assert tx.goods_receipt_id == receipt["id"]

    # Issuing stock must not rewrite the cumulative inbound quantity.
    _authenticate_session(client, warehouse)
    csrf = _csrf(client, app)
    issue = client.post("/warehouse/api/issue", json={
        "csrf_token": csrf,
        "warehouse_id": "WH-FLOW-0001",
        "material_id": material_id,
        "issue_quantity": 3,
        "project_no": project_no,
        "contractor": "E2E Contractor",
        "reference_no": "ISSUE-E2E-001",
    })
    assert issue.status_code == 200, issue.get_json()
    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 5
        issue_event = DomainAuditEvent.query.filter_by(
            company_name=company,
            action="warehouse.issue_recorded",
        ).one()
        assert issue_event.actor_user_id == warehouse.id

    # Another tenant cannot read the inbound chain.
    other = _persist_user(app, "flow-other@example.com", AccessLevel.warehouse, "Other Inbound EPC")
    _authenticate_session(client, other)
    assert client.get(f"/warehouse/api/goods-receipts/{receipt['id']}").status_code == 404
    assert client.get(f"/warehouse/api/osd-reports/{gr_payload['osd']['id']}").status_code == 404


def test_full_public_api_lifecycle_with_release_and_delivery(client, app):
    company = "Inbound E2E EPC"
    engineer = _persist_user(app, "flow-engineer@example.com", AccessLevel.engineering, company)
    buyer = _persist_user(app, "flow-buyer@example.com", AccessLevel.purchase, company)
    project_manager = _persist_user(app, "flow-pm@example.com", AccessLevel.project_manager, company)
    delivery_user = _persist_user(app, "flow-delivery@example.com", AccessLevel.delivery, company)
    warehouse = _persist_user(app, "flow-warehouse@example.com", AccessLevel.warehouse, company)
    quality = _persist_user(app, "flow-quality@example.com", AccessLevel.quality, company)
    supplier = _persist_user(app, "flow-supplier@example.com", AccessLevel.supplier, company)

    with app.app_context():
        project = Project(project_no="FLOW-001", project_name="Inbound E2E Project", company_name=company)
        db.session.add(project)
        db.session.commit()
        project_id = project.id
        project_no = project.project_no

    # Stage 1 — Engineering creates a coded material through the public API.
    _authenticate_session(client, engineer)
    csrf = _csrf(client, app)
    material_response = client.post("/api/material-master", json={
        "csrf_token": csrf,
        "family": "Pipe",
        "material_name": "Carbon Steel Pipe",
        "description": "12 inch carbon steel pipe",
        "unit": "EA",
        "discipline": "Piping",
        "standard": "ASME B36.10",
        "grade": "A106 Gr B",
        "size": "12 inch",
        "inspection_required": True,
        "lot_control": True,
        "heat_control": True,
        "certificate_required": True,
    })
    assert material_response.status_code == 201, material_response.get_json()
    material = material_response.get_json()["material"]
    material_id = material["id"]
    material_code = material["material_code"]

    # Stage 2–3 — Engineering records quantified demand as an MR.
    csrf = _csrf(client, app)
    mr_response = client.post("/material_requisitions/api/material_requisitions", json={
        "csrf_token": csrf,
        "mr_no": "MR-9001",
        "subject": "12 inch Carbon Steel Pipe",
        "material_id": material_id,
        "item_code": material_code,
        "material_description": "12 inch carbon steel pipe",
        "quantity": 10,
        "unit": "EA",
        "project_no": project_no,
        "discipline": "Piping",
        "required_date": date.today().isoformat(),
        "priority": "High",
        "standard_specification": "ASME B36.10 / A106 Gr B",
    })
    assert mr_response.status_code == 201, mr_response.get_json()
    assert mr_response.get_json()["mr_nos"] == ["MR-9001"]
    with app.app_context():
        mr = MaterialRequisition.query.filter_by(company_name=company, mr_no="MR-9001").one()
        mr_id = mr.id
        assert mr.quality_status == "pending"

    # Stage 4 gate — QC clears the pre-purchase requirements; PM approves the MR.
    _authenticate_session(client, quality)
    csrf = _csrf(client, app)
    pre_purchase_qc = client.patch(
        f"/quality_control/api/material-requisitions/{mr_id}/review",
        json={"csrf_token": csrf, "status": "passed", "remarks": "ITP and material certificates reviewed"},
    )
    assert pre_purchase_qc.status_code == 200, pre_purchase_qc.get_json()

    _authenticate_session(client, project_manager)
    approval = client.post("/material_requisitions/api/approve", json={
        "mr_no": "MR-9001",
        "approval_status": "approved",
        "comments": "Engineering scope and quantity approved",
    })
    assert approval.status_code == 200, approval.get_json()

    # Procurement creates the PO through the same tenant-scoped, QC-gated route used by the UI.
    _authenticate_session(client, buyer)
    po_response = client.post("/purchase_order/create_purchase_order", data={
        "order_no": "PO-9001",
        "project_id": str(project_id),
        "supplier_id": str(supplier.id),
        "material_requisition_id": str(mr_id),
        "total_price": "10000",
    })
    assert po_response.status_code == 302, po_response.get_data(as_text=True)
    with app.app_context():
        po = PurchaseOrder.query.filter_by(company_name=company, order_no="PO-9001").one()
        po_id = po.id
        po_item = PurchaseOrderItem.query.filter_by(purchase_order_id=po_id).one()
        assert po_item.material_requisition_id == mr_id
        assert po_item.material_id == material_id
        assert po_item.quantity == 10

    # Stage 4 release — procurement releases the pending PO through the public API.
    _authenticate_session(client, buyer)
    csrf = _csrf(client, app)
    release_response = client.post(
        f"/purchase_order/api/purchase-orders/{po_id}/release",
        json={"csrf_token": csrf},
    )
    assert release_response.status_code == 200, release_response.get_json()
    assert release_response.get_json()["purchase_order"]["status"] == "issued"

    # Stage 5 — Logistics creates a delivery through the public API.
    _authenticate_session(client, delivery_user)
    csrf = _csrf(client, app)
    delivery_response = client.post("/delivery/api/deliveries", json={
        "csrf_token": csrf,
        "order_id": po_id,
        "delivery_id": "DLV-9901",
        "status": "delivered",
        "delivered_date": date.today().isoformat(),
        "remarks": "Public API E2E delivery",
    })
    assert delivery_response.status_code == 201, delivery_response.get_json()
    delivery_id = delivery_response.get_json()["delivery"]["id"]
    duplicate_delivery = client.post("/delivery/api/deliveries", json={
        "csrf_token": csrf,
        "order_id": po_id,
        "delivery_id": "DLV-9901",
        "status": "delivered",
        "delivered_date": date.today().isoformat(),
        "remarks": "Public API E2E delivery",
    })
    assert duplicate_delivery.status_code == 200
    assert duplicate_delivery.get_json()["idempotent"] is True
    assert duplicate_delivery.get_json()["delivery"]["id"] == delivery_id
    conflicting_delivery = client.post("/delivery/api/deliveries", json={
        "csrf_token": csrf,
        "order_id": po_id,
        "delivery_id": "DLV-9901",
        "status": "delivered",
        "delivered_date": date.today().isoformat(),
        "remarks": "Conflicting retry payload",
    })
    assert conflicting_delivery.status_code == 409

    _authenticate_session(client, buyer)
    csrf = _csrf(client, app)
    pl_response = client.post("/warehouse/api/packing-lists", json={
        "csrf_token": csrf,
        "delivery_id": delivery_id,
        "packing_list_no": "PL-FLOW-0001",
        "packing_list_date": date.today().isoformat(),
        "vehicle_no": "TRK-E2E",
        "package_count": 2,
        "lines": [{
            "material_id": material_id,
            "quantity": 10,
            "package_no": "PKG-01",
            "lot_no": "LOT-E2E-01",
            "heat_no": "HEAT-E2E-01",
        }],
    })
    assert pl_response.status_code == 201, pl_response.get_json()
    pl_payload = pl_response.get_json()
    pl_id = pl_payload["id"]
    pl_line_id = pl_payload["lines"][0]["id"]
    assert pl_payload["packing_list_no"] == "PL-FLOW-0001"

    _authenticate_session(client, warehouse)
    csrf = _csrf(client, app)
    gr_response = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-FLOW-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 8,
            "storage_location_id": "RACK-A01",
        }],
    })
    assert gr_response.status_code == 201, gr_response.get_json()
    gr_payload = gr_response.get_json()
    receipt = gr_payload["receipt"]
    assert receipt["packing_list_id"] == pl_id
    assert receipt["lines"][0]["expected_qty"] == 10
    assert receipt["lines"][0]["received_qty"] == 8
    assert receipt["lines"][0]["variance_qty"] == -2
    assert receipt["lines"][0]["inspection_status"] == "pending"
    assert gr_payload["osd"] is not None
    assert gr_payload["osd"]["status"] == "open"

    # Retrying the exact same POST must return the original receipt, not post stock twice.
    retry = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-FLOW-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 8,
            "storage_location_id": "RACK-A01",
        }],
    })
    assert retry.status_code == 200, retry.get_json()
    assert retry.get_json()["idempotent_replay"] is True
    assert retry.get_json()["receipt"]["id"] == receipt["id"]

    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 0
        assert inventory.quarantine_qty == 8
        assert GoodsReceipt.query.filter_by(id=receipt["id"], company_name=company).one()
        assert OSDReport.query.filter_by(goods_receipt_id=receipt["id"], company_name=company).count() == 1

    _authenticate_session(client, quality)
    csrf = _csrf(client, app)
    qc_response = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed", "remarks": "E2E accepted"},
    )
    assert qc_response.status_code == 200, qc_response.get_json()
    qc_payload = qc_response.get_json()
    assert qc_payload["quality_control"]["status"] == "passed"
    assert qc_payload["receipt_line"]["inspection_status"] == "passed"
    assert qc_payload["inventory"]["quarantine_qty"] == 0
    assert qc_payload["inventory"]["available_qty"] == 8

    # A second pass must not release the same stock twice.
    csrf = _csrf(client, app)
    repeat = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed"},
    )
    assert repeat.status_code == 200, repeat.get_json()
    assert repeat.get_json()["inventory"]["available_qty"] == 8
    assert repeat.get_json()["inventory"]["quarantine_qty"] == 0

    # A later failed re-inspection must revoke the previous release and quarantine stock again.
    csrf = _csrf(client, app)
    failed_again = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "failed", "remarks": "Re-inspection failed"},
    )
    assert failed_again.status_code == 200, failed_again.get_json()
    assert failed_again.get_json()["inventory"]["available_qty"] == 0
    assert failed_again.get_json()["inventory"]["quarantine_qty"] == 8

    _authenticate_session(client, quality)
    csrf = _csrf(client, app)
    restored = client.patch(
        f"/quality_control/api/receipt-inspections/{receipt['lines'][0]['id']}",
        json={"csrf_token": csrf, "status": "passed", "remarks": "Re-inspection accepted"},
    )
    assert restored.status_code == 200, restored.get_json()
    assert restored.get_json()["inventory"]["available_qty"] == 8
    assert restored.get_json()["inventory"]["quarantine_qty"] == 0

    # Resolve the generated OS&D disposition through its public endpoint.
    _authenticate_session(client, warehouse)
    csrf = _csrf(client, app)
    disposition_response = client.patch(
        f"/warehouse/api/osd-reports/{gr_payload['osd']['id']}",
        json={"csrf_token": csrf, "status": "resolved", "remarks": "E2E disposition accepted"},
    )
    assert disposition_response.status_code == 200, disposition_response.get_json()

    _authenticate_session(client, warehouse)
    assert client.get("/warehouse/api/inventory").status_code == 200
    assert client.get("/warehouse/api/transactions").status_code == 200
    assert client.get(f"/warehouse/api/goods-receipts/{receipt['id']}").status_code == 200
    assert client.get(f"/warehouse/api/osd-reports/{gr_payload['osd']['id']}").status_code == 200
    # Reconciliation must expose the complete inbound quantity chain.
    reconciliation = client.get("/reports/reconciliation")
    assert reconciliation.status_code == 200
    body = reconciliation.get_data(as_text=True)
    assert "Material Reconciliation" in body
    assert "MR → PO → Delivery → Packing List → GRN → QC → Warehouse" in body
    assert "MR Qty" in body and "QC Passed" in body and "WH Quarantine" in body

    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 8
        assert inventory.quarantine_qty == 0

        tx = __import__("models").WarehouseTransaction.query.filter_by(
            company_name=company, receipt_line_id=receipt["lines"][0]["id"]
        ).one()
        assert tx.quantity == 8
        assert tx.packing_list_id == pl_id
        assert tx.goods_receipt_id == receipt["id"]
        audit_events = DomainAuditEvent.query.filter_by(company_name=company).all()
        actions = {event.action for event in audit_events}
        assert sum(event.action == "delivery.created" for event in audit_events) == 1
        assert {
            "material.created",
            "mr.created",
            "mr.pre_purchase_qc_reviewed",
            "mr.approval_decided",
            "purchase_order.created",
            "purchase_order.released",
            "delivery.created",
            "receipt.qc_disposition_changed",
            "warehouse.disposition_updated",
        }.issubset(actions)
        assert all(event.actor_user_id is not None for event in audit_events)
        qc_events = DomainAuditEvent.query.filter_by(
            company_name=company,
            entity_type="goods_receipt_line",
            entity_id=str(receipt["lines"][0]["id"]),
            action="receipt.qc_disposition_changed",
        ).order_by(DomainAuditEvent.created_at.asc(), DomainAuditEvent.id.asc()).all()
        assert len(qc_events) == 4
        assert all(event.actor_user_id == quality.id for event in qc_events)
        assert [__import__("json").loads(event.after_data)["inspection_status"] for event in qc_events] == [
            "passed", "passed", "failed", "passed"
        ]

        # ORM-level mutation is rejected; PostgreSQL additionally has a database trigger.
        qc_events[0].action = "tampered"
        import pytest
        with pytest.raises(ValueError, match="immutable"):
            db.session.flush()
        db.session.rollback()

    # Issuing stock must not rewrite the cumulative inbound quantity.
    _authenticate_session(client, warehouse)
    csrf = _csrf(client, app)
    issue = client.post("/warehouse/api/issue", json={
        "csrf_token": csrf,
        "warehouse_id": "WH-FLOW-0001",
        "material_id": material_id,
        "issue_quantity": 3,
        "project_no": project_no,
        "contractor": "E2E Contractor",
        "reference_no": "ISSUE-E2E-001",
    })
    assert issue.status_code == 200, issue.get_json()
    with app.app_context():
        inventory = WarehouseInventory.query.filter_by(
            company_name=company, warehouse_id="WH-FLOW-0001", material_id=material_id
        ).one()
        assert inventory.received_qty == 8
        assert inventory.available_qty == 5

    # Another tenant cannot read the inbound chain.
    other = _persist_user(app, "flow-other@example.com", AccessLevel.warehouse, "Other Inbound EPC")
    _authenticate_session(client, other)
    assert client.get(f"/warehouse/api/goods-receipts/{receipt['id']}").status_code == 404
    assert client.get(f"/warehouse/api/osd-reports/{gr_payload['osd']['id']}").status_code == 404



def _po_gate_fixture(app, company="PO Server Gate EPC"):
    from models import Project, MaterialMaster, MaterialRequisition, ApprovalStatus
    buyer = _persist_user(app, "po-server-buyer@example.com", AccessLevel.purchase, company)
    supplier = _persist_user(app, "po-server-supplier@example.com", AccessLevel.supplier, "PO Server Supplier")
    other = _persist_user(app, "po-server-other@example.com", AccessLevel.engineering, "Other PO Server EPC")
    with app.app_context():
        project = Project(project_no="PSG-001", project_name="PO Server Gate", company_name=company)
        other_project = Project(project_no="PSG-002", project_name="Other PO Server Gate", company_name=other.company_name)
        db.session.add_all([project, other_project])
        db.session.flush()

        def make_mr(mr_no, owner, owner_project, approval, qc):
            material = MaterialMaster(
                material_code=f"MAT-{mr_no}", family_code="PIP",
                material_name="Gate Pipe", description="Gate test pipe", unit="EA",
                discipline="Piping",
                fingerprint=(f"po-server:{mr_no}").encode().hex().ljust(64, "0")[:64],
                company_name=owner.company_name, created_by=owner.id,
                status="active", lifecycle_status="active", inspection_required=True,
            )
            db.session.add(material)
            db.session.flush()
            mr = MaterialRequisition.from_dict({
                "mr_no": mr_no, "material_id": material.id,
                "item_code": material.material_code,
                "material_description": material.description,
                "quantity": 4, "project_no": owner_project.project_no,
                "discipline": "Piping", "status": approval,
            }, owner.company_name, owner.id)
            mr.status = ApprovalStatus(approval)
            mr.quality_status = qc
            db.session.add(mr)
            db.session.flush()
            return mr

        pending_mr = make_mr("MR-9101", buyer, project, "pending", "passed")
        failed_qc_mr = make_mr("MR-9102", buyer, project, "approved", "failed")
        valid_mr = make_mr("MR-9103", buyer, project, "approved", "passed")
        foreign_mr = make_mr("MR-9104", other, other_project, "approved", "passed")
        ids = {
            "project": project.id,
            "other_project": other_project.id,
            "pending": pending_mr.id,
            "failed_qc": failed_qc_mr.id,
            "valid": valid_mr.id,
            "foreign": foreign_mr.id,
        }
        db.session.commit()
    return buyer, supplier, ids


def test_po_server_side_gate_rejects_forged_mr_and_project_choices(client, app, monkeypatch):
    from forms.material_forms import PurchaseOrderForm

    buyer, supplier, ids = _po_gate_fixture(app)
    # Bypass WTForms choice validation deliberately: the route must re-authorize IDs.
    monkeypatch.setattr(PurchaseOrderForm, "validate_on_submit", lambda self: True)
    _authenticate_session(client, buyer)
    base = {
        "project_id": str(ids["project"]),
        "supplier_id": str(supplier.id),
        "total_price": "4000",
    }
    for mr_id, order_no in (
        (ids["pending"], "PO-PSG-1"),
        (ids["failed_qc"], "PO-PSG-2"),
        (ids["foreign"], "PO-PSG-3"),
    ):
        response = client.post(
            "/purchase_order/create_purchase_order",
            data={**base, "order_no": order_no, "material_requisition_id": str(mr_id)},
        )
        assert response.status_code == 400
    mismatch = client.post(
        "/purchase_order/create_purchase_order",
        data={
            **base, "order_no": "PO-PSG-4",
            "project_id": str(ids["other_project"]),
            "material_requisition_id": str(ids["valid"]),
        },
    )
    assert mismatch.status_code == 400
    with app.app_context():
        assert PurchaseOrder.query.filter_by(company_name=buyer.company_name).count() == 0


def test_po_and_item_roll_back_together_if_audit_recording_fails(client, app, monkeypatch):
    from forms.material_forms import PurchaseOrderForm

    buyer, supplier, ids = _po_gate_fixture(app, company="PO Atomic Gate EPC")
    monkeypatch.setattr(PurchaseOrderForm, "validate_on_submit", lambda self: True)

    def fail_audit(**_kwargs):
        raise RuntimeError("simulated audit persistence failure")

    monkeypatch.setattr("blueprints.purchase_order.record_domain_event", fail_audit)
    _authenticate_session(client, buyer)
    response = client.post(
        "/purchase_order/create_purchase_order",
        data={
            "order_no": "PO-9105",
            "project_id": str(ids["project"]),
            "supplier_id": str(supplier.id),
            "material_requisition_id": str(ids["valid"]),
            "total_price": "4000",
        },
    )
    assert response.status_code == 500
    with app.app_context():
        assert PurchaseOrder.query.filter_by(company_name=buyer.company_name).count() == 0
        assert PurchaseOrderItem.query.count() == 0


def test_purchase_order_page_uses_registered_server_rendered_form(client, app):
    buyer = _persist_user(app, "po-page-buyer@example.com", AccessLevel.purchase, "PO Page EPC")
    _authenticate_session(client, buyer)
    response = client.get("/purchase_order/create_purchase_order")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Create Purchase Order from Approved MR" in body
    assert 'name="material_requisition_id"' in body
    assert 'name="project_id"' in body
    assert 'name="supplier_id"' in body
    assert 'name="total_price"' in body


def test_tender_award_rejects_foreign_tender_and_non_supplier_bidder(client, app):
    from models import Tender, TenderStatus, Bid, BidStatus, ApprovalStatus

    buyer_a = _persist_user(app, "tender-buyer-a@example.com", AccessLevel.purchase, "Tender EPC A")
    buyer_b = _persist_user(app, "tender-buyer-b@example.com", AccessLevel.purchase, "Tender EPC B")
    invalid_supplier = _persist_user(app, "tender-invalid-supplier@example.com", AccessLevel.engineering, "Tender EPC B")
    with app.app_context():
        project = Project(project_no="TND-9101", project_name="Tender Security", company_name=buyer_b.company_name)
        db.session.add(project)
        db.session.flush()
        material = MaterialMaster(
            material_code="TND-PIPE-9101", family_code="PIP",
            material_name="Tender Pipe", description="Tender security pipe",
            unit="EA", discipline="Piping",
            fingerprint="a" * 64, company_name=buyer_b.company_name,
            created_by=buyer_b.id, status="active", lifecycle_status="active",
            inspection_required=True,
        )
        db.session.add(material)
        db.session.flush()
        mr = MaterialRequisition.from_dict({
            "mr_no": "MR-9201", "material_id": material.id,
            "item_code": material.material_code,
            "material_description": material.description,
            "quantity": 5, "project_no": project.project_no,
            "discipline": "Piping", "status": "approved",
        }, buyer_b.company_name, buyer_b.id)
        mr.status = ApprovalStatus.approved
        mr.quality_status = "passed"
        db.session.add(mr)
        db.session.flush()
        tender = Tender(
            tender_no="TND-9101", project_id=project.id,
            material_requisition_id=mr.id, status=TenderStatus.open,
            created_by=buyer_b.id, company_name=buyer_b.company_name,
            company_id=buyer_b.company_id,
        )
        db.session.add(tender)
        db.session.flush()
        bid = Bid(
            tender_id=tender.id, supplier_id=invalid_supplier.id,
            bid_amount=500, status=BidStatus.pending,
            company_name=invalid_supplier.company_name,
            company_id=invalid_supplier.company_id,
        )
        db.session.add(bid)
        db.session.commit()
        tender_id, bid_id = tender.id, bid.id

    _authenticate_session(client, buyer_a)
    foreign = client.post(
        f"/purchase_order/tenders/{tender_id}",
        data={"action": "accept_bid", "bid_id": str(bid_id)},
    )
    assert foreign.status_code == 404

    _authenticate_session(client, buyer_b)
    invalid_bid = client.post(
        f"/purchase_order/tenders/{tender_id}",
        data={"action": "accept_bid", "bid_id": str(bid_id)},
    )
    assert invalid_bid.status_code == 302
    with app.app_context():
        tender = db.session.get(Tender, tender_id)
        bid = db.session.get(Bid, bid_id)
        assert tender.status == TenderStatus.open
        assert bid.status == BidStatus.pending
        assert PurchaseOrder.query.filter_by(company_name=buyer_b.company_name).count() == 0


def test_delivery_api_rejects_foreign_tenant_purchase_order(client, app):
    from models import PurchaseOrder, PurchaseOrderStatus

    delivery_user = _persist_user(app, "delivery-tenant-a@example.com", AccessLevel.delivery, "Delivery Tenant A")
    buyer = _persist_user(app, "delivery-tenant-b@example.com", AccessLevel.purchase, "Delivery Tenant B")
    supplier = _persist_user(app, "delivery-supplier-b@example.com", AccessLevel.supplier, "Delivery Supplier B")
    with app.app_context():
        project = Project(
            project_no="DLV-TEN-001", project_name="Foreign Delivery Project",
            company_name=buyer.company_name,
        )
        db.session.add(project)
        db.session.flush()
        po = PurchaseOrder(
            order_no="PO-9301", project_id=project.id, user_id=buyer.id,
            supplier_id=supplier.id, total_price=900,
            status=PurchaseOrderStatus.issued, company_name=buyer.company_name,
            company_id=buyer.company_id,
        )
        db.session.add(po)
        db.session.commit()
        po_id = po.id

    _authenticate_session(client, delivery_user)
    csrf = _csrf(client, app)
    response = client.post("/delivery/api/deliveries", json={
        "csrf_token": csrf, "order_id": po_id,
        "delivery_id": "DLV-9301", "status": "delivered",
        "delivered_date": date.today().isoformat(),
    })
    assert response.status_code == 404
    with app.app_context():
        assert Delivery.query.filter_by(order_id=po_id).count() == 0
