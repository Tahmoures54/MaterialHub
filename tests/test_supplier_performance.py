"""Supplier OTIF and QC attribution regression tests."""
from datetime import date, timedelta

from extensions import db
from models import (
    AccessLevel, Delivery, DeliveryStatus, InspectionStatus, Project, MaterialMaster,
    PurchaseOrder, PurchaseOrderStatus, QualityControl,
)
from tests.test_app_integration import _persist_user
from utils import compute_supplier_performance


def test_supplier_quality_uses_qc_linked_to_supplier_po_not_inspector_id(app):
    buyer_company = "Supplier Score EPC"
    supplier = _persist_user(app, "score-supplier@example.com", AccessLevel.supplier, "Supplier Org")
    buyer = _persist_user(app, "score-buyer@example.com", AccessLevel.purchase, buyer_company)
    inspector = _persist_user(app, "score-inspector@example.com", AccessLevel.quality, buyer_company)

    with app.app_context():
        project = Project(
            project_no="SCORE-001",
            project_name="Supplier Score Project",
            company_name=buyer_company,
        )
        db.session.add(project)
        db.session.flush()
        material = MaterialMaster(
            material_code="SCORE-PIPE-001", family_code="PIP",
            material_name="Supplier Score Pipe", description="Supplier score material",
            unit="EA", discipline="Piping", fingerprint="b" * 64,
            company_name=buyer_company, company_id=buyer.company_id,
            created_by=buyer.id, status="active", lifecycle_status="active",
            inspection_required=True,
        )
        db.session.add(material)
        db.session.flush()
        po = PurchaseOrder(
            order_no="PO-88001", project_id=project.id, user_id=buyer.id,
            supplier_id=supplier.id, total_price=1250,
            status=PurchaseOrderStatus.delivered,
            issued_date=date.today() - timedelta(days=60),
            delivered_date=date.today(), company_name=buyer_company,
        )
        db.session.add(po)
        db.session.flush()
        db.session.add(Delivery(
            order_id=po.id, material_id=material.id, user_id=buyer.id,
            delivery_id="DLV-88001", status=DeliveryStatus.delayed,
            delivered_date=date.today(), company_id=buyer.company_id,
            company_name=buyer_company,
        ))
        db.session.add(QualityControl(
            order_id=po.id, material_id=material.id, user_id=inspector.id,
            status=InspectionStatus.failed, company_id=buyer.company_id,
            company_name=buyer_company,
        ))
        db.session.commit()
        supplier_id = supplier.id

    with app.app_context():
        score = compute_supplier_performance(
            supplier_id, buyer_company=buyer_company, sla_days=30,
            persist=False, include_identity=False,
        )

    assert score["orders_count"] == 1
    assert score["evaluated_count"] == 1
    assert score["delayed_count"] == 1
    assert score["on_time_count"] == 0
    assert score["quality_score"] == 0.0
    assert score["overall_score"] == 10.0
    assert "supplier_name" not in score
    assert "company_name" not in score


def test_supplier_performance_query_count_is_bounded_with_many_deliveries(app):
    from sqlalchemy import event

    buyer_company = "Supplier Query EPC"
    supplier = _persist_user(app, "supplier-query@example.com", AccessLevel.supplier, "Supplier Query Org")
    buyer = _persist_user(app, "buyer-query@example.com", AccessLevel.purchase, buyer_company)
    inspector = _persist_user(app, "inspector-query@example.com", AccessLevel.quality, buyer_company)
    with app.app_context():
        project = Project(
            project_no="SUP-Q-001", project_name="Supplier Query Project",
            company_name=buyer_company,
        )
        db.session.add(project)
        db.session.flush()
        material = MaterialMaster(
            material_code="SUP-Q-PIPE", family_code="PIP",
            material_name="Supplier Query Pipe", description="Supplier query material",
            unit="EA", discipline="Piping", fingerprint="c" * 64,
            company_name=buyer_company, company_id=buyer.company_id,
            created_by=buyer.id, status="active", lifecycle_status="active",
            inspection_required=True,
        )
        db.session.add(material)
        db.session.flush()
        for index in range(12):
            po = PurchaseOrder(
                order_no=f"PO-{9200 + index}", project_id=project.id,
                user_id=buyer.id, supplier_id=supplier.id, total_price=1000 + index,
                status=PurchaseOrderStatus.delivered, issued_date=date.today() - timedelta(days=40),
                delivered_date=date.today(), company_name=buyer_company,
            )
            db.session.add(po)
            db.session.flush()
            db.session.add(Delivery(
                order_id=po.id, material_id=material.id, user_id=buyer.id,
                delivery_id=f"DLV-{9200 + index:04d}",
                status=DeliveryStatus.delayed if index % 2 else DeliveryStatus.delivered,
                delivered_date=date.today(), company_id=buyer.company_id,
                company_name=buyer_company,
            ))
            db.session.add(QualityControl(
                order_id=po.id, material_id=material.id, user_id=inspector.id,
                status=InspectionStatus.failed if index % 3 == 0 else InspectionStatus.passed,
                company_id=buyer.company_id, company_name=buyer_company,
            ))
        db.session.commit()

        statements = []
        def count_select(_conn, _cursor, statement, _parameters, _context, _executemany):
            if statement.lstrip().lower().startswith("select"):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", count_select)
        try:
            score = compute_supplier_performance(
                supplier.id, buyer_company=buyer_company,
                persist=False, include_identity=False,
            )
        finally:
            event.remove(db.engine, "before_cursor_execute", count_select)

    assert score["orders_count"] == 12
    assert score["evaluated_count"] == 12
    assert len(statements) <= 6
