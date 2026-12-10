"""Supplier OTIF and QC attribution regression tests."""
from datetime import date, timedelta

from extensions import db
from models import (
    AccessLevel,
    Delivery,
    DeliveryStatus,
    InspectionStatus,
    Project,
    PurchaseOrder,
    PurchaseOrderStatus,
    QualityControl,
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

        po = PurchaseOrder(
            order_no="PO-88001",
            project_id=project.id,
            user_id=buyer.id,
            supplier_id=supplier.id,
            total_price=1250,
            status=PurchaseOrderStatus.delivered,
            issued_date=date.today() - timedelta(days=60),
            delivered_date=date.today(),
            company_name=buyer_company,
        )
        db.session.add(po)
        db.session.flush()

        db.session.add(Delivery(
            order_id=po.id,
            user_id=buyer.id,
            delivery_id="DLV-88001",
            status=DeliveryStatus.delayed,
            delivered_date=date.today(),
            company_name=buyer_company,
        ))
        db.session.add(QualityControl(
            order_id=po.id,
            user_id=inspector.id,
            status=InspectionStatus.failed,
            company_name=buyer_company,
        ))
        db.session.commit()
        supplier_id = supplier.id

    with app.app_context():
        score = compute_supplier_performance(
            supplier_id,
            buyer_company=buyer_company,
            sla_days=30,
            persist=False,
        )

    assert score["orders_count"] == 1
    assert score["evaluated_count"] == 1
    assert score["delayed_count"] == 1
    assert score["on_time_count"] == 0
    # QC.user_id is the inspector. The failed inspection must still be
    # attributed to the supplier through the linked purchase order.
    assert score["quality_score"] == 0.0
    assert score["overall_score"] == 10.0
