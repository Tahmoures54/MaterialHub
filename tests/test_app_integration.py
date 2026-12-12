"""Flask integration tests for MaterialHub."""
import io
from datetime import date, timedelta

import pytest

flask = pytest.importorskip("flask")

from app import create_app
from extensions import db
from models import (
    AccessLevel,
    CompanyRegistry,
    ApprovalStatus,
    ContactInquiry,
    Delivery,
    DeliveryStatus,
    InspectionStatus,
    MaterialRequisition,
    Project,
    PurchaseOrder,
    PurchaseOrderStatus,
    QualityControl,
    User,
    WarehouseInventory,
    MaterialMaster,
)
from utils import generate_next_mr_no, generate_next_po_no


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_liveness_and_readiness(client):
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.get_json()["check"] == "liveness"
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.get_json()["status"] == "ready"


def test_public_landing_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"From Engineering Requests" in response.data
    assert b"Warehousing &amp; Live Inventory." in response.data
    assert b"real-time online inventory visibility" in response.data
    assert b"One connected platform for material procurement, supply chain, warehouse operations and real-time online inventory visibility." in response.data
    assert b"Start 45-Day Free Trial" in response.data
    assert b"Explore the Workflow" in response.data


def test_growth_pages_are_registered(client):
    demo = client.get("/demo", follow_redirects=False)
    pricing = client.get("/pricing", follow_redirects=False)

    assert demo.status_code == 302
    assert demo.headers["Location"].endswith("/#sample-workflow")
    assert pricing.status_code == 302
    assert "/auth/login" in pricing.headers["Location"]
    assert client.get("/contact").status_code == 200


def test_help_center_is_at_canonical_url(client):
    assert client.get("/help/").status_code == 200
    assert client.get("/getting-started").status_code in (200, 302)


def test_workspace_requires_login(client):
    response = client.get("/workspace/", follow_redirects=False)
    assert response.status_code in (302, 401)


def test_legacy_role_dashboard_route_is_retained_only_as_a_redirect():
    app = create_app("testing")
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert "/workspace/<role>" in rules
    assert "/workspace/api/kpis" not in rules
    assert "/material_requisitions/" in rules or "/material_requisitions" in rules
    assert "/purchase_order/" in rules or "/purchase_order" in rules


def test_auth_aliases(client):
    assert client.get("/register", follow_redirects=False).status_code == 302
    assert client.get("/login", follow_redirects=False).status_code == 302


def test_contact_inquiry_is_persisted(client, app):
    response = client.post("/contact", data={
        "name": "Sara Engineer",
        "email": "sara@example.com",
        "company": "EPC Co",
        "message": "Need a warehouse demo",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        inquiry = ContactInquiry.query.filter_by(email="sara@example.com").first()
        assert inquiry is not None
        assert inquiry.company == "EPC Co"


def _ensure_test_material(app, user, material_code, description=None):
    """Create a test Material Master row without switching sessions mid-transaction."""
    from contextlib import nullcontext
    from flask import has_app_context

    context = nullcontext() if has_app_context() else app.app_context()
    with context:
        material = MaterialMaster.query.filter_by(
            material_code=material_code, company_name=user.company_name
        ).first()
        if material:
            return material
        material = MaterialMaster(
            material_code=material_code,
            family_code="PIP",
            material_name=description or material_code,
            description=description or material_code,
            unit="EA",
            discipline="Piping",
            fingerprint=(f"test:{user.company_name}:{material_code}").encode().hex().ljust(64, "0")[:64],
            company_name=user.company_name,
            created_by=user.id,
            status="active",
            lifecycle_status="active",
        )
        db.session.add(material)
        db.session.commit()
        db.session.refresh(material)
        db.session.expunge(material)
        return material


def test_material_requisition_from_dict_and_numbering(app):
    with app.app_context():
        user = User(
            company_name="Acme EPC",
            company_email="pm@acme.test",
            company_phone="+989121111111",
            full_name="Project Lead",
            company_address="Tehran",
            country="IR",
            access_level=AccessLevel.project_manager,
            totp_confirmed=True,
        )
        db.session.add(user)
        db.session.commit()
        mr_no = generate_next_mr_no("Acme EPC")
        material = _ensure_test_material(app, user, "PIPE-12CS", "12-inch CS Pipe")
        mr = MaterialRequisition.from_dict({
            "mr_no": mr_no,
            "material_id": material.id,
            "item_code": "PIPE-12CS",
            "material_description": "12-inch CS Pipe",
            "quantity": 10,
            "required_date": date.today() + timedelta(days=14),
            "project_no": "PRJ-100",
            "discipline": "Piping",
        }, "Acme EPC", user_id=user.id)
        db.session.add(mr)
        db.session.commit()
        assert mr.project_id is not None
        assert mr.status == ApprovalStatus.pending
        mr.update_from_dict({"quantity": 12, "status": "approved"})
        db.session.commit()
        assert mr.quantity == 12
        assert mr.status == ApprovalStatus.approved
        assert generate_next_po_no("Acme EPC").startswith("PO-")


def test_observability_endpoints(client):
    assert client.get("/metrics").status_code == 200
    assert client.get("/health/live").headers.get("X-Request-ID")
    assert client.get("/health/ready").headers.get("X-Request-ID")


def _authenticate_session(client, user):
    with client.session_transaction() as session:
        session["_user_id"] = str(getattr(user, "id", user))
        session["_fresh"] = True


def _persist_user(app, email, role=AccessLevel.engineering, company="Auth EPC", admin=False):
    with app.app_context():
        normalized_company = CompanyRegistry.normalize_name(company)
        registry = CompanyRegistry.query.filter_by(normalized_name=normalized_company).one_or_none()
        if registry is None:
            registry = CompanyRegistry(company_name=company, normalized_name=normalized_company)
            db.session.add(registry)
            db.session.flush()
        user = User(
            company_id=registry.id,
            company_name=company,
            company_email=email,
            company_phone="+989129999999",
            full_name="Auth Test User",
            company_address="Test Address",
            country="IR",
            access_level=role,
            is_admin=admin,
            totp_secret=User.encrypt_totp_secret("JBSWY3DPEHPK3PXP"),
            totp_confirmed=True,
        )
        db.session.add(user)
        db.session.commit()
        db.session.refresh(user)
        db.session.expunge(user)
        return user


def test_authenticated_home_and_logout(client, app):
    user = _persist_user(app, "logout@example.com")
    _authenticate_session(client, user)
    assert client.get("/").status_code in (200, 302)
    response = client.get("/auth/logout", follow_redirects=False)
    assert response.status_code == 302


def test_auth_invalid_totp_and_unknown_user(client, app):
    user = _persist_user(app, "totp@example.com")
    invalid_code_response = client.post("/auth/login", data={
        "email": user.company_email,
        "totp_code": "000000",
        "submit": "Login",
    })
    missing_user_response = client.post("/auth/login", data={
        "email": "missing@example.com",
        "totp_code": "000000",
        "submit": "Login",
    })
    assert invalid_code_response.status_code == missing_user_response.status_code == 200
    generic_message = b"Unable to sign in with those details"
    assert generic_message in invalid_code_response.data
    assert generic_message in missing_user_response.data
    assert b"No account found" not in missing_user_response.data

def test_auth_reset_and_change_password_pages(client, app):
    assert client.get("/auth/reset_password_request").status_code == 200
    assert client.get("/auth/change_password", follow_redirects=False).status_code in (302, 401)
    user = _persist_user(app, "change@example.com")
    _authenticate_session(client, user)
    assert client.get("/auth/change_password", follow_redirects=True).status_code == 200


def test_material_requisition_api_workflow_and_tenant_boundary(client, app):
    user = _persist_user(app, "engineer@example.com", AccessLevel.engineering, "Acme EPC")
    other = _persist_user(app, "other@example.com", AccessLevel.engineering, "Other EPC")
    _authenticate_session(client, user)
    material = _ensure_test_material(app, user, "PIPE-API", "API Pipe")
    payload = {
        "material_id": material.id,
        "item_code": "PIPE-API",
        "material_description": "API Pipe",
        "quantity": 5,
        "project_no": "PRJ-API",
        "discipline": "Piping",
    }
    created = client.post("/material_requisitions/api/material_requisitions", json=payload)
    assert created.status_code == 201
    mr_no = created.get_json()["mr_nos"][0]
    assert client.get("/material_requisitions/api/material_requisitions").status_code == 200
    assert client.get(f"/material_requisitions/api/material_requisitions/{mr_no}").status_code == 200
    updated = client.put(
        f"/material_requisitions/api/material_requisitions/{mr_no}",
        json={"quantity": 7},
    )
    assert updated.status_code == 200
    assert client.get("/material_requisitions/api/generate_mr_no").status_code == 200
    assert client.post(
        "/material_requisitions/api/approve",
        json={"mr_no": mr_no, "approval_status": "approved"},
    ).status_code == 403

    _authenticate_session(client, other)
    assert client.get(
        f"/material_requisitions/api/material_requisitions/{mr_no}"
    ).status_code == 404


def test_material_requisition_csv_export_and_import(client, app):
    user = _persist_user(app, "csv@example.com", AccessLevel.engineering, "CSV EPC")
    _authenticate_session(client, user)
    _ensure_test_material(app, user, "PIPE-CSV", "CSV Pipe")
    csv_body = (
        "mr_no,subject,material_code,item_code,material_description,discipline,required_date,"
        "unit_of_measure,quantity,priority,project_no\n"
        ",Pipe,PIPE-CSV,PIPE-CSV,CSV Pipe,Piping,2026-10-01,EA,3,Normal,PRJ-CSV\n"
    )
    imported = client.post(
        "/material_requisitions/api/upload_csv",
        data={"file": (io.BytesIO(csv_body.encode("utf-8")), "mrs.csv")},
        content_type="multipart/form-data",
    )
    assert imported.status_code == 201
    exported = client.get("/material_requisitions/api/export_csv")
    assert exported.status_code == 200
    assert b"MR-" in exported.data


def test_material_requisition_delete_and_access_control(client, app):
    user = _persist_user(app, "delete@example.com", AccessLevel.engineering, "Delete EPC")
    _authenticate_session(client, user)
    material = _ensure_test_material(app, user, "DEL-1", "Delete Me")
    created = client.post("/material_requisitions/api/material_requisitions", json={
        "material_id": material.id,
        "item_code": "DEL-1",
        "material_description": "Delete Me",
        "quantity": 1,
        "project_no": "PRJ-DEL",
        "discipline": "Piping",
    })
    mr_no = created.get_json()["mr_nos"][0]
    assert client.delete(
        f"/material_requisitions/api/material_requisitions/{mr_no}"
    ).status_code == 200
    assert client.delete(
        "/material_requisitions/api/material_requisitions/MR-9999"
    ).status_code == 404

    supplier = _persist_user(
        app, "supplier-access@example.com", AccessLevel.supplier, "Delete EPC"
    )
    _authenticate_session(client, supplier)
    assert client.post("/material_requisitions/api/material_requisitions", json={
        "item_code": "NOPE",
        "material_description": "Nope",
        "quantity": 1,
        "project_no": "PRJ-DEL",
        "discipline": "Piping",
    }).status_code == 403


def test_public_robots_and_sitemap(client):
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert b"Disallow: /admin" in robots.data
    assert b"Sitemap:" in robots.data

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert sitemap.mimetype in ("application/xml", "text/xml")
    # Legacy marketing URLs redirect to homepage sections and must not be
    # advertised as independent canonical pages in the sitemap.
    for path in ("/", "/contact"):
        assert path.encode() in sitemap.data
    assert b"/demo" not in sitemap.data
    assert b"/pricing" not in sitemap.data


def test_end_to_end_procurement_delivery_qc_warehouse_tenant_boundary(client, app):
    """Exercise the core operational chain and verify tenant-scoped reads."""
    project = Project(project_no="E2E-001", project_name="E2E Project", company_name="E2E EPC")
    engineer = _persist_user(
        app, "e2e-engineer@example.com", AccessLevel.engineering, "E2E EPC"
    )
    purchase = _persist_user(
        app, "e2e-purchase@example.com", AccessLevel.purchase, "E2E EPC"
    )
    delivery_user = _persist_user(
        app, "e2e-delivery@example.com", AccessLevel.delivery, "E2E EPC"
    )
    quality = _persist_user(
        app, "e2e-quality@example.com", AccessLevel.quality, "E2E EPC"
    )
    warehouse = _persist_user(
        app, "e2e-warehouse@example.com", AccessLevel.warehouse, "E2E EPC"
    )
    other = _persist_user(
        app, "e2e-other@example.com", AccessLevel.warehouse, "Other E2E"
    )
    supplier = _persist_user(
        app, "e2e-supplier@example.com", AccessLevel.supplier, "E2E EPC"
    )

    with app.app_context():
        db.session.add(project)
        db.session.flush()
        material = MaterialMaster(
            material_code="E2E-PIPE", family_code="PIP", material_name="E2E Pipe",
            description="E2E Pipe", unit="EA", discipline="Piping",
            fingerprint=("test:E2E EPC:E2E-PIPE").encode().hex().ljust(64, "0")[:64],
            company_name="E2E EPC", created_by=engineer.id, status="active", lifecycle_status="active",
        )
        db.session.add(material)
        db.session.flush()
        mr = MaterialRequisition.from_dict({
            "mr_no": "MR-0001",
            "material_id": material.id,
            "item_code": "E2E-PIPE",
            "material_description": "E2E Pipe",
            "quantity": 10,
            "project_no": "E2E-001",
            "discipline": "Piping",
        }, "E2E EPC", engineer.id)
        db.session.add(mr)
        db.session.flush()
        po = PurchaseOrder(
            order_no="PO-0001",
            project_id=project.id,
            user_id=purchase.id,
            supplier_id=supplier.id,
            total_price=1000,
            status=PurchaseOrderStatus.issued,
            company_name="E2E EPC",
        )
        db.session.add(po)
        db.session.flush()
        delivery = Delivery(
            order_id=po.id,
            user_id=delivery_user.id,
            delivery_id="DLV-0001",
            status=DeliveryStatus.delivered,
            company_name="E2E EPC",
        )
        qc = QualityControl(
            order_id=po.id,
            user_id=quality.id,
            status=InspectionStatus.passed,
            company_name="E2E EPC",
        )
        inventory = WarehouseInventory(
            warehouse_id="WH-E2E-0001",
            delivery_id=delivery.delivery_id,
            item_code="E2E-PIPE",
            material_description="E2E Pipe",
            received_qty=10,
            unit="EA",
            receipt_date=date.today(),
            project_no="E2E-001",
            company_name="E2E EPC",
            user_id=warehouse.id,
        )
        db.session.add_all([delivery, qc, inventory])
        db.session.commit()

    _authenticate_session(client, engineer)
    assert client.get("/purchase_order/get_purchase_orders").status_code == 200
    assert client.get("/delivery/get_deliveries").status_code == 200
    assert client.get("/quality_control/get_quality_controls").status_code == 200
    assert client.get("/warehouse/api/inventory").status_code == 200

    _authenticate_session(client, other)
    assert client.get("/purchase_order/get_purchase_orders").status_code == 200
    assert b"PO-0001" not in client.get("/purchase_order/get_purchase_orders").data
    assert b"DLV-0001" not in client.get("/delivery/get_deliveries").data
    assert b"E2E-PIPE" not in client.get("/warehouse/api/inventory").data


def test_xlsx_material_intelligence_import(client, app):
    """Exercise the real XLSX parser, not only the CSV path."""
    from openpyxl import Workbook

    user = _persist_user(app, "xlsx@example.com", AccessLevel.engineering, "XLSX EPC")
    _authenticate_session(client, user)

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["item_code", "material_description", "quantity", "required_date"])
    sheet.append(["VALVE-XLSX", "Gate Valve", 4, "2026-10-15"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)

    response = client.post(
        "/excel-import",
        data={"file": (buffer, "materials.xlsx")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    assert b"VALVE-XLSX" in response.data
    assert b"Gate Valve" in response.data


def test_contact_form_accepts_database_aligned_max_lengths(client, app):
    email = ("a" * 242) + "@example.com"
    response = client.post("/contact", data={
        "name": "N" * 120,
        "email": email,
        "company": "C" * 160,
        "message": "M",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        inquiry = ContactInquiry.query.filter_by(email=email).first()
        assert inquiry is not None
        assert len(inquiry.email) == 254
        assert len(inquiry.company) == 160


def test_first_company_admin_lands_on_role_focused_workspace(client, app):
    owner = _persist_user(
        app, "first-owner@example.com", AccessLevel.project_manager, "First Setup EPC"
    )
    with app.app_context():
        company_admin = db.session.get(User, owner.id)
        company_admin.is_company_admin = True
        registry = CompanyRegistry.query.filter_by(
            normalized_name=CompanyRegistry.normalize_name("First Setup EPC")
        ).one()
        registry.admin_user_id = company_admin.id
        db.session.commit()
    _authenticate_session(client, owner)

    first_visit = client.get("/workspace/", follow_redirects=False)
    assert first_visit.status_code == 200
    assert b"Company Admin" in first_visit.data
    assert b"Material Requisition (MR)" in first_visit.data
    assert b"/workspace/stages/material-requisition" in first_visit.data
    assert b"Add team members" in first_visit.data

    with app.app_context():
        teammate = User(
            company_name="First Setup EPC",
            company_email="engineer-first@example.com",
            company_phone=None,
            full_name="First Engineer",
            company_address="Test Address",
            country="IR",
            access_level=AccessLevel.engineering,
            totp_secret=User.encrypt_totp_secret("JBSWY3DPEHPK3PXP"),
            totp_confirmed=False,
        )
        db.session.add(teammate)
        db.session.commit()

    after_team_setup = client.get("/workspace/", follow_redirects=False)
    assert after_team_setup.status_code == 200
    assert b"Company Admin" in after_team_setup.data
    assert b"THE CANONICAL MATERIAL FLOW" in after_team_setup.data
    assert b"/workspace/stages/material-coding" in after_team_setup.data
    assert b"Manage company team" in after_team_setup.data



def test_platform_admin_email_promotes_an_existing_account(client, app, monkeypatch):
    existing_user = _persist_user(
        app, "platform-operator@example.com", AccessLevel.engineering, "Platform Operator EPC"
    )
    monkeypatch.setenv("PLATFORM_ADMIN_EMAIL", "PLATFORM-OPERATOR@example.com")
    _authenticate_session(client, existing_user)

    response = client.get("/workspace/", follow_redirects=False)
    assert response.status_code == 200
    assert b"Platform Admin" in response.data
    assert b"Material Requisition (MR)" in response.data
    assert b"/workspace/stages/material-requisition" in response.data
    with app.app_context():
        persisted = db.session.get(User, existing_user.id)
        assert persisted.is_admin is True


def test_delivery_role_is_routed_to_logistics_workspace(client, app):
    delivery_user = _persist_user(
        app, "logistics-user@example.com", AccessLevel.delivery, "Logistics EPC"
    )
    _authenticate_session(client, delivery_user)

    response = client.get("/workspace/", follow_redirects=True)
    assert response.status_code == 200
    assert b"Delivery &amp; Logistics" in response.data
    assert b"Delivery" in response.data
    assert b"/workspace/stages/delivery" in response.data



def test_material_requisition_approval_is_a_one_way_controlled_transition(client, app):
    """Only a project manager may decide a pending MR; decided MRs are immutable."""
    engineer = _persist_user(app, "mr-lock-engineer@example.com", AccessLevel.engineering, "MR Lock EPC")
    manager = _persist_user(app, "mr-lock-manager@example.com", AccessLevel.project_manager, "MR Lock EPC")
    _authenticate_session(client, engineer)
    material = _ensure_test_material(app, engineer, "MR-LOCK-PIPE", "Locked Pipe")
    created = client.post("/material_requisitions/api/material_requisitions", json={
        "material_id": material.id,
        "item_code": "MR-LOCK-PIPE",
        "material_description": "Locked Pipe",
        "quantity": 4,
        "project_no": "MR-LOCK-PRJ",
        "discipline": "Piping",
        "status": "approved",  # must be ignored on both JSON and CSV submission paths
    })
    assert created.status_code == 201, created.get_json()
    mr_no = created.get_json()["mr_nos"][0]
    with app.app_context():
        submitted_mr = MaterialRequisition.query.filter_by(
            mr_no=mr_no, company_name="MR Lock EPC"
        ).one()
        assert submitted_mr.status == ApprovalStatus.pending

    # Engineering cannot bypass the approval endpoint by changing status in an edit.
    forged = client.put(
        f"/material_requisitions/api/material_requisitions/{mr_no}",
        json={"status": "approved", "quantity": 99},
    )
    assert forged.status_code == 409

    _authenticate_session(client, manager)
    approved = client.post("/material_requisitions/api/approve", json={
        "mr_no": mr_no,
        "approval_status": "approved",
        "comments": "Approved for procurement",
    })
    assert approved.status_code == 200, approved.get_json()

    # A decision is final: no second approval/rejection and no engineering edits/deletes.
    repeated_decision = client.post("/material_requisitions/api/approve", json={
        "mr_no": mr_no,
        "approval_status": "rejected",
    })
    assert repeated_decision.status_code == 409

    _authenticate_session(client, engineer)
    locked_edit = client.put(
        f"/material_requisitions/api/material_requisitions/{mr_no}",
        json={"quantity": 99},
    )
    assert locked_edit.status_code == 409
    locked_delete = client.delete(
        f"/material_requisitions/api/material_requisitions/{mr_no}"
    )
    assert locked_delete.status_code == 409

    with app.app_context():
        mr = MaterialRequisition.query.filter_by(
            mr_no=mr_no, company_name="MR Lock EPC"
        ).one()
        assert mr.status == ApprovalStatus.approved
        assert mr.quantity == 4
        assert mr.remarks == "Approved for procurement"
