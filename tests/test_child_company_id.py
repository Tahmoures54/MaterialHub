"""Regression tests for [LOW-3]: child line tables must have company_id stamped.

Covers the four child "line" models identified in the tenant-isolation audit
(issue #48):
  - PackingListLine      (created via POST /warehouse/api/packing-lists)
  - GoodsReceiptLine     (created via POST /warehouse/api/goods-receipts)
  - OSDReportLine        (auto-created when a goods receipt has a quantity variance)
  - PurchaseOrderItem    (created via POST /purchase_order/award_tender/<int:tender_id>)

Before the fix, the production constructors omitted ``company_id=``, so new
rows were written with NULL. ``company_filter()`` excludes NULL rows
(fail-closed), so a future ``tenant_query(Child)`` would silently return zero
rows for the caller's own tenant.

These tests exercise the production endpoints end-to-end and verify that the
created child row carries the caller's ``company_id``.
"""
import hashlib
import os
from datetime import date, timedelta

import pytest
from itsdangerous import URLSafeTimedSerializer

flask = pytest.importorskip("flask")

from extensions import db
from models import (
    AccessLevel,
    ApprovalStatus,
    CompanyRegistry,
    Delivery,
    DeliveryStatus,
    GoodsReceipt,
    GoodsReceiptLine,
    MaterialMaster,
    MaterialRequisition,
    OSDReportLine,
    PackingList,
    PackingListLine,
    Project,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    Tender,
    TenderStatus,
    User,
)
from utils import generate_next_mr_no, generate_next_po_no, generate_next_tender_no
from tests.test_app_integration import _persist_user, _authenticate_session, _ensure_test_material


def _csrf(client, app):
    """Create a signed CSRF token bound to the test client's session."""
    field_name = app.config.get("WTF_CSRF_FIELD_NAME", "csrf_token")
    secret_key = app.config.get("WTF_CSRF_SECRET_KEY") or app.secret_key
    raw_token = hashlib.sha1(os.urandom(64)).hexdigest()
    with client.session_transaction() as session:
        session[field_name] = raw_token
    serializer = URLSafeTimedSerializer(secret_key, salt="wtf-csrf-token")
    return serializer.dumps(raw_token)


def _seed_tenant_environment(app, buyer_email, company_name):
    """Seed a tenant with user, project, material, MR, PO, delivery.

    Returns a dict of ids that the test can POST against the warehouse
    endpoints. All rows are stamped with the tenant's company_id.
    """
    buyer = _persist_user(app, buyer_email, AccessLevel.purchase, company_name)
    warehouse_user = _persist_user(app, buyer_email.replace("@", "-wh@"), AccessLevel.warehouse, company_name)
    supplier = _persist_user(app, buyer_email.replace("@", "-supplier@"), AccessLevel.supplier, company_name + " Supplier")

    with app.app_context():
        company = CompanyRegistry.query.filter_by(
            normalized_name=CompanyRegistry.normalize_name(company_name)
        ).one()
        company_id = company.id

        project = Project(
            project_no="PRJ-LOW3",
            project_name="Low-3 Project",
            company_name=company_name,
            company_id=company_id,
        )
        db.session.add(project)
        db.session.flush()

        material = MaterialMaster(
            material_code="LOW3-PIPE",
            family_code="PIP",
            material_name="Low-3 Pipe",
            description="Low-3 Pipe",
            unit="EA",
            discipline="Piping",
            fingerprint=("test:" + company_name + ":LOW3-PIPE").encode().hex().ljust(64, "0")[:64],
            company_name=company_name,
            company_id=company_id,
            created_by=buyer.id,
            status="active",
            lifecycle_status="active",
        )
        db.session.add(material)
        db.session.flush()

        mr = MaterialRequisition.from_dict({
            "mr_no": generate_next_mr_no(company_name),
            "material_id": material.id,
            "item_code": "LOW3-PIPE",
            "material_description": "Low-3 Pipe",
            "quantity": 10,
            "required_date": date.today() + timedelta(days=14),
            "project_no": "PRJ-LOW3",
            "discipline": "Piping",
        }, company_name, user_id=buyer.id)
        mr.status = ApprovalStatus.approved
        db.session.add(mr)
        db.session.flush()

        po = PurchaseOrder(
            order_no=generate_next_po_no(company_name),
            project_id=project.id,
            user_id=buyer.id,
            supplier_id=supplier.id,
            total_price=1000,
            status=PurchaseOrderStatus.issued,
            issued_date=date.today(),
            company_name=company_name,
            company_id=company_id,
        )
        db.session.add(po)
        db.session.flush()

        po_item = PurchaseOrderItem(
            company_id=company_id,
            purchase_order_id=po.id,
            material_requisition_id=mr.id,
            material_id=material.id,
            quantity=10,
            unit_price=100,
        )
        db.session.add(po_item)

        delivery = Delivery(
            order_id=po.id,
            user_id=buyer.id,
            delivery_id="DLV-0001",
            status=DeliveryStatus.delivered,
            company_name=company_name,
            company_id=company_id,
        )
        db.session.add(delivery)
        db.session.commit()

        return {
            "buyer": buyer,
            "warehouse_user": warehouse_user,
            "supplier": supplier,
            "company_id": company_id,
            "company_name": company_name,
            "delivery_id": delivery.id,
            "material_id": material.id,
            "po_id": po.id,
        }


def test_packing_list_line_stamps_company_id(client, app):
    """POST /warehouse/api/packing-lists must stamp company_id on each line."""
    env = _seed_tenant_environment(app, "low3-buyer-pl@example.com", "Low3 PL Co")
    _authenticate_session(client, env["buyer"])
    csrf = _csrf(client, app)

    response = client.post("/warehouse/api/packing-lists", json={
        "csrf_token": csrf,
        "delivery_id": env["delivery_id"],
        "packing_list_no": "PL-LOW3-0001",
        "packing_list_date": date.today().isoformat(),
        "vehicle_no": "TRK-LOW3",
        "package_count": 1,
        "lines": [{
            "material_id": env["material_id"],
            "quantity": 10,
            "package_no": "PKG-LOW3-01",
        }],
    })
    assert response.status_code == 201, response.get_json()
    line_id = response.get_json()["lines"][0]["id"]

    with app.app_context():
        line = db.session.get(PackingListLine, line_id)
        assert line is not None
        assert line.company_id == env["company_id"], (
            "PackingListLine.company_id must be stamped from current_user.company_id; "
            "got %r, expected %r" % (line.company_id, env["company_id"])
        )


def test_goods_receipt_line_stamps_company_id(client, app):
    """POST /warehouse/api/goods-receipts must stamp company_id on each line."""
    env = _seed_tenant_environment(app, "low3-buyer-gr@example.com", "Low3 GR Co")
    _authenticate_session(client, env["buyer"])
    csrf = _csrf(client, app)

    pl_response = client.post("/warehouse/api/packing-lists", json={
        "csrf_token": csrf,
        "delivery_id": env["delivery_id"],
        "packing_list_no": "PL-LOW3-GR-0001",
        "packing_list_date": date.today().isoformat(),
        "vehicle_no": "TRK-LOW3-GR",
        "package_count": 1,
        "lines": [{
            "material_id": env["material_id"],
            "quantity": 10,
            "package_no": "PKG-LOW3-GR-01",
        }],
    })
    assert pl_response.status_code == 201, pl_response.get_json()
    pl_id = pl_response.get_json()["id"]
    pl_line_id = pl_response.get_json()["lines"][0]["id"]

    _authenticate_session(client, env["warehouse_user"])
    csrf = _csrf(client, app)
    gr_response = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-LOW3-GR-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 10,
            "storage_location_id": "RACK-LOW3-01",
        }],
    })
    assert gr_response.status_code == 201, gr_response.get_json()
    gr_line_id = gr_response.get_json()["receipt"]["lines"][0]["id"]

    with app.app_context():
        line = db.session.get(GoodsReceiptLine, gr_line_id)
        assert line is not None
        assert line.company_id == env["company_id"], (
            "GoodsReceiptLine.company_id must be stamped from current_user.company_id; "
            "got %r, expected %r" % (line.company_id, env["company_id"])
        )


def test_osd_report_line_stamps_company_id(client, app):
    """OSDReportLine auto-created on quantity variance must carry company_id."""
    env = _seed_tenant_environment(app, "low3-buyer-osd@example.com", "Low3 OSD Co")
    _authenticate_session(client, env["buyer"])
    csrf = _csrf(client, app)

    pl_response = client.post("/warehouse/api/packing-lists", json={
        "csrf_token": csrf,
        "delivery_id": env["delivery_id"],
        "packing_list_no": "PL-LOW3-OSD-0001",
        "packing_list_date": date.today().isoformat(),
        "vehicle_no": "TRK-LOW3-OSD",
        "package_count": 1,
        "lines": [{
            "material_id": env["material_id"],
            "quantity": 10,
            "package_no": "PKG-LOW3-OSD-01",
        }],
    })
    assert pl_response.status_code == 201, pl_response.get_json()
    pl_id = pl_response.get_json()["id"]
    pl_line_id = pl_response.get_json()["lines"][0]["id"]

    _authenticate_session(client, env["warehouse_user"])
    csrf = _csrf(client, app)
    # Receive 8 instead of 10 -> 2 SHORT variance -> OSDReportLine auto-created.
    gr_response = client.post("/warehouse/api/goods-receipts", json={
        "csrf_token": csrf,
        "packing_list_id": pl_id,
        "warehouse_id": "WH-LOW3-OSD-0001",
        "receipt_date": date.today().isoformat(),
        "final_receipt": True,
        "lines": [{
            "packing_list_line_id": pl_line_id,
            "received_qty": 8,
            "storage_location_id": "RACK-LOW3-OSD-01",
        }],
    })
    assert gr_response.status_code == 201, gr_response.get_json()
    gr_payload = gr_response.get_json()
    assert gr_payload.get("osd"), "Expected an auto-generated OSD report for the 2-unit variance"

    osd_id = gr_payload["osd"]["id"]

    with app.app_context():
        osd_lines = OSDReportLine.query.filter_by(osd_report_id=osd_id).all()
        assert osd_lines, "OSDReportLine rows should have been created for the variance"
        for line in osd_lines:
            assert line.company_id == env["company_id"], (
                "OSDReportLine.company_id must be stamped from current_user.company_id; "
                "got %r, expected %r" % (line.company_id, env["company_id"])
            )


def test_purchase_order_item_stamps_company_id_via_tender_award(client, app):
    """POST /purchase_order/award_tender/<id> must stamp company_id on the PO item."""
    env = _seed_tenant_environment(app, "low3-buyer-po@example.com", "Low3 PO Co")
    buyer = env["buyer"]
    supplier = env["supplier"]
    company_id = env["company_id"]

    with app.app_context():
        # Re-fetch the MR id and material id in this app context.
        mr = MaterialRequisition.query.filter_by(company_name=env["company_name"]).first()
        tender = Tender(
            tender_no=generate_next_tender_no(env["company_name"]),
            material_requisition_id=mr.id,
            project_id=Project.query.filter_by(company_name=env["company_name"]).first().id,
            company_name=env["company_name"],
            company_id=company_id,
            status=TenderStatus.open,
            created_by=buyer.id,
        )
        db.session.add(tender)
        db.session.flush()
        from models import Bid
        bid = Bid(
            tender_id=tender.id,
            supplier_id=supplier.id,
            bid_amount=5000,
            company_name=env["company_name"],
            company_id=company_id,
        )
        db.session.add(bid)
        db.session.commit()
        tender_id = tender.id
        bid_id = bid.id

    _authenticate_session(client, buyer)
    csrf = _csrf(client, app)
    response = client.post(
        f"/purchase_order/tenders/{tender_id}",
        data={
            "csrf_token": csrf,
            "action": "accept_bid",
            "bid_id": str(bid_id),
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    # The endpoint redirects on success (302 to /purchase_order/get_purchase_orders)
    # or on failure (302 back to tender detail with a flash message).
    assert response.status_code == 302, response.get_data(as_text=True)[:500]

    with app.app_context():
        mr_id = MaterialRequisition.query.filter_by(
            company_name=env["company_name"]
        ).first().id
        item = PurchaseOrderItem.query.filter_by(
            material_requisition_id=mr_id
        ).first()
        assert item is not None, (
            "PurchaseOrderItem should have been created by tender award; "
            "check that the accept_bid path executed (response redirected to %s)"
            % response.headers.get("Location")
        )
        assert item.company_id == company_id, (
            "PurchaseOrderItem.company_id must be stamped from current_user.company_id; "
            "got %r, expected %r" % (item.company_id, company_id)
        )
