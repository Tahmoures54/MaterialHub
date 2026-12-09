from flask import Blueprint, render_template, redirect, url_for, jsonify, abort
from flask_login import current_user, login_required
from datetime import date

from models import (
    MaterialRequisition, PurchaseOrder, SupplierMaterial, Delivery,
    WarehouseInventory, QualityControl, Tender, User, Project, AccessLevel,
    ApprovalStatus, PurchaseOrderStatus, DeliveryStatus, InspectionStatus,
    WorkflowStatus, Bid, TenderStatus, CompanyRegistry,
)

role_workspace_bp = Blueprint("role_workspace", __name__, url_prefix="/workspace")

ROLE_ALIASES = {
    "owner": "admin", "administrator": "admin", "admin": "admin",
    "project manager": "project_manager", "project_manager": "project_manager",
    "engineering": "engineering", "engineer": "engineering",
    "procurement": "procurement", "purchasing": "procurement", "buyer": "procurement", "purchase": "procurement",
    "warehouse": "warehouse", "storekeeper": "warehouse", "stores": "warehouse", "delivery": "delivery", "logistics": "delivery",
    "quality": "quality", "qc": "quality", "qa": "quality",
    "supplier": "supplier", "supply manager": "supply_manager", "supply_manager": "supply_manager", "vendor": "supplier",
}

WORKSPACE_TEMPLATES = {
    "admin": "workspaces/admin.html",
    "company_admin": "workspaces/project_manager.html",
    "project_manager": "workspaces/project_manager.html",
    "engineering": "workspaces/engineering.html",
    "procurement": "workspaces/procurement.html",
    "warehouse": "workspaces/warehouse.html",
    "delivery": "workspaces/delivery.html",
    "quality": "workspaces/quality.html",
    "supplier": "workspaces/supplier.html",
    "supply_manager": "workspaces/supplier.html",
}


def normalize_role(value):
    key = str(getattr(value, "value", value) or "").strip().lower().replace("-", " ").replace("_", " ")
    return ROLE_ALIASES.get(key, "project_manager")


def user_role():
    if getattr(current_user, "is_admin", False):
        return "admin"
    if getattr(current_user, "is_company_admin", False):
        registry = CompanyRegistry.query.filter_by(id=getattr(current_user, "company_id", None)).first()
        if registry and registry.company_type == "supplier":
            return "supply_manager"
        return "company_admin"
    access = getattr(current_user, "access_level", None)
    if access is not None:
        return normalize_role(access)
    for attr in ("role", "user_role", "role_name"):
        value = getattr(current_user, attr, None)
        if value:
            return normalize_role(value)
    return "project_manager"


def _company_query(model):
    query = model.query
    if not getattr(current_user, "is_admin", False) and (hasattr(model, "company_name") or hasattr(model, "company_id")):
        tenant_id = getattr(current_user, "company_id", None)
        if tenant_id is not None and hasattr(model, "company_id"):
            query = query.filter(model.company_id == tenant_id)
        elif hasattr(model, "company_name"):
            query = query.filter(model.company_name == current_user.company_name)
        else:
            query = query.filter(False)
    return query


def _safe_count(builder):
    try:
        return int(builder() or 0)
    except Exception:
        return 0


def company_setup_snapshot():
    """Return real, tenant-scoped setup progress for the company workspace."""
    company_id = getattr(current_user, "company_id", None)
    company = current_user.company_name

    def scoped_count(model):
        query = model.query
        if company_id is not None and hasattr(model, "company_id"):
            query = query.filter(model.company_id == company_id)
        else:
            query = query.filter_by(company_name=company)
        return query.count()

    team_size = _safe_count(lambda: scoped_count(User))
    projects = _safe_count(lambda: scoped_count(Project))
    requisitions = _safe_count(lambda: scoped_count(MaterialRequisition))
    purchase_orders = _safe_count(lambda: scoped_count(PurchaseOrder))
    warehouse_records = _safe_count(lambda: scoped_count(WarehouseInventory))
    return {
        "team_members": max(team_size - 1, 0),
        "team_ready": team_size > 1,
        "projects": projects,
        "requisitions": requisitions,
        "purchase_orders": purchase_orders,
        "warehouse_records": warehouse_records,
    }


def workspace_kpis(role):
    today = date.today()
    total_mrs = _safe_count(lambda: _company_query(MaterialRequisition).count())
    pending_mrs = _safe_count(lambda: _company_query(MaterialRequisition).filter(
        MaterialRequisition.status == ApprovalStatus.pending).count())
    overdue_mrs = _safe_count(lambda: _company_query(MaterialRequisition).filter(
        MaterialRequisition.required_date < today,
        MaterialRequisition.status != ApprovalStatus.rejected).count())
    open_pos = _safe_count(lambda: _company_query(PurchaseOrder).filter(
        PurchaseOrder.status.in_([PurchaseOrderStatus.pending, PurchaseOrderStatus.issued])).count())
    delayed_deliveries = _safe_count(lambda: _company_query(Delivery).filter(
        Delivery.status == DeliveryStatus.delayed).count())
    in_transit_deliveries = _safe_count(lambda: _company_query(Delivery).filter(
        Delivery.status == DeliveryStatus.in_transit).count())
    pending_receipts = _safe_count(lambda: _company_query(Delivery).filter(
        Delivery.status == DeliveryStatus.delivered).count())
    inventory_lines = _safe_count(lambda: _company_query(WarehouseInventory).count())
    pending_qc = _safe_count(lambda: _company_query(QualityControl).filter(
        QualityControl.status == InspectionStatus.pending).count())
    failed_qc = _safe_count(lambda: _company_query(QualityControl).filter(
        QualityControl.status == InspectionStatus.failed).count())
    open_tenders = _safe_count(lambda: _company_query(Tender).filter(
        Tender.status == TenderStatus.open).count())
    supplier_query = User.query.filter_by(access_level=AccessLevel.supplier)
    user_query = User.query
    if not getattr(current_user, "is_admin", False):
        supplier_query = supplier_query.filter(User.company_id == current_user.company_id)
        user_query = user_query.filter(User.company_id == current_user.company_id)
    suppliers = _safe_count(lambda: supplier_query.count())
    users = _safe_count(lambda: user_query.count())
    pending_warehouse = _safe_count(lambda: _company_query(WarehouseInventory).filter(
        WarehouseInventory.workflow_status == WorkflowStatus.warehouse).count())

    # Supplier-centric metrics (ownership by supplier_id / user_id, not company_name)
    supplier_materials = _safe_count(lambda: SupplierMaterial.query.filter_by(
        user_id=current_user.id).count())
    supplier_open_pos = _safe_count(lambda: PurchaseOrder.query.filter(
        PurchaseOrder.supplier_id == current_user.id,
        PurchaseOrder.status.in_([PurchaseOrderStatus.pending, PurchaseOrderStatus.issued]),
    ).count())
    supplier_open_tenders = _safe_count(lambda: Tender.query.filter_by(
        status=TenderStatus.open).count())
    supplier_bids = _safe_count(lambda: Bid.query.filter_by(
        supplier_id=current_user.id).count())
    supplier_deliveries = _safe_count(lambda: Delivery.query.join(
        PurchaseOrder, Delivery.order_id == PurchaseOrder.id
    ).filter(PurchaseOrder.supplier_id == current_user.id).count())

    mapping = {
        "company_admin": [
            ("Company Users", users),
            ("Suppliers", suppliers),
            ("Open Purchase Orders", open_pos),
            ("Pending Inspections", pending_qc),
        ],
        "project_manager": [
            ("Pending Approvals", pending_mrs),
            ("Overdue Requisitions", overdue_mrs),
            ("Open Purchase Orders", open_pos),
            ("Delayed Deliveries", delayed_deliveries),
        ],
        "engineering": [
            ("Pending MR Reviews", pending_mrs),
            ("Overdue Need Dates", overdue_mrs),
            ("Total Material Requisitions", total_mrs),
            ("Company Projects", _safe_count(lambda: _company_query(Project).count())),
        ],
        "procurement": [
            ("Pending Requisitions", pending_mrs),
            ("Open Purchase Orders", open_pos),
            ("RFQs / Tenders", open_tenders),
            ("Delayed Deliveries", delayed_deliveries),
        ],
        "delivery": [
            ("In Transit", in_transit_deliveries),
            ("Delayed Deliveries", delayed_deliveries),
            ("Open Purchase Orders", open_pos),
            ("Delivery Records", _safe_count(lambda: _company_query(Delivery).count())),
        ],
        "warehouse": [
            ("Inventory Records", inventory_lines),
            ("Delivered Shipments", pending_receipts),
            ("Awaiting Warehouse Processing", pending_warehouse),
            ("Pending Inspections", pending_qc),
        ],
        "quality": [
            ("Pending Inspections", pending_qc),
            ("Failed Inspections", failed_qc),
            ("Delayed Deliveries", delayed_deliveries),
            ("Inventory Records", inventory_lines),
        ],
        "supplier": [
            ("Listed Materials", supplier_materials),
            ("Open Tenders", supplier_open_tenders),
            ("Assigned POs", supplier_open_pos),
            ("My Bids", supplier_bids),
        ],
        "supply_manager": [
            ("Listed Materials", supplier_materials),
            ("Open Tenders", supplier_open_tenders),
            ("Assigned POs", supplier_open_pos),
            ("My Bids", supplier_bids),
        ],
        "admin": [
            ("Users", users),
            ("Suppliers", suppliers),
            ("Open Purchase Orders", open_pos),
            ("Pending Inspections", pending_qc),
        ],
    }
    # supplier_deliveries reserved for future KPI expansion
    _ = supplier_deliveries
    return [{"label": label, "value": value} for label, value in mapping.get(role, mapping["project_manager"])]


STAGE_DASHBOARDS = {
    "material-coding": {
        "number": "01", "title": "Material Coding System",
        "subtitle": "Build and maintain a consistent, reusable material catalogue for your projects.",
        "purpose": "Find standard materials, review technical attributes and add approved items to your company library.",
        "actions": [
            {"label": "Open Material Catalogue", "endpoint": "material_master.catalog", "description": "Browse and manage coded materials."},
        ],
        "template": "dashboard/stages/material_coding.html",
    },
    "engineering-demand": {
        "number": "02", "title": "Engineering Demand",
        "subtitle": "Translate project engineering requirements into a clear, traceable demand.",
        "purpose": "Prepare the material scope and supporting information before formal requisition and procurement.",
        "actions": [
            {"label": "Open Engineering / Project Workspace", "endpoint": "project_dashboard.dashboard", "description": "Review project setup and assigned responsibilities."},
            {"label": "Open Material Requisitions", "endpoint": "material_requisitions.material_requisitions", "description": "Continue from demand preparation to an MR."},
        ],
        "template": "dashboard/stages/engineering_demand.html",
    },
    "material-requisition": {
        "number": "03", "title": "Material Requisition (MR)",
        "subtitle": "Create, import, review and track formal material requisitions.",
        "purpose": "Keep quantities, required dates, priorities and approval status visible to the responsible teams.",
        "actions": [
            {"label": "Manage Material Requisitions", "endpoint": "material_requisitions.material_requisitions", "description": "Open the MR register and workflow."},
        ],
        "template": "dashboard/stages/material_requisition.html",
    },
    "technical-review-po": {
        "number": "04", "title": "Technical Review & Purchase Orders",
        "subtitle": "Move approved demand through technical review, sourcing and purchase-order control.",
        "purpose": "Coordinate tendering, supplier selection, purchase orders and procurement follow-up.",
        "actions": [
            {"label": "Purchase Orders", "endpoint": "purchase_order.purchase_order", "description": "Open the purchase-order workspace."},
            {"label": "Tenders & Supplier Bids", "endpoint": "purchase_order.manage_tenders", "description": "Review sourcing events and supplier bids."},
            {"label": "PO Register", "endpoint": "purchase_order.get_purchase_orders", "description": "Track issued and pending purchase orders."},
        ],
        "template": "dashboard/stages/technical_review_po.html",
    },
    "delivery": {
        "number": "05", "title": "Delivery",
        "subtitle": "Track dispatches, shipments, expected dates and delivery exceptions.",
        "purpose": "Give procurement, logistics and the receiving team a shared view of material movement.",
        "actions": [
            {"label": "Delivery Overview", "endpoint": "delivery.delivery_order", "description": "Open the delivery workspace."},
            {"label": "Track Deliveries", "endpoint": "delivery.get_deliveries", "description": "Review shipment records and status."},
            {"label": "Record a Delivery", "endpoint": "delivery.create_delivery", "description": "Register a new delivery event."},
        ],
        "template": "dashboard/stages/delivery.html",
    },
    "receiving-qc": {
        "number": "06", "title": "Receiving & Quality Control",
        "subtitle": "Verify delivered quantities, record receipt documents and inspect material quality.",
        "purpose": "Connect packing lists and goods receipts with inspection results and non-conformance handling.",
        "actions": [
            {"label": "Goods Receiving", "endpoint": "warehouse.warehouse_operations", "description": "Open receiving and goods-receipt operations."},
            {"label": "Quality Control", "endpoint": "quality_control.quality_control", "description": "Review inspections and quality records."},
        ],
        "template": "dashboard/stages/receiving_qc.html",
    },
    "warehouse-issue": {
        "number": "07", "title": "Warehouse & Issue",
        "subtitle": "Control available stock, storage locations, traceability and material issue.",
        "purpose": "Maintain an accurate inventory balance and record every issue or transfer.",
        "actions": [
            {"label": "Warehouse Operations", "endpoint": "warehouse.warehouse_operations", "description": "Receive, locate, transfer and issue materials."},
            {"label": "Warehouse Reports", "endpoint": "warehouse.warehouse_reports", "description": "Review stock and warehouse activity reports."},
        ],
        "template": "dashboard/stages/warehouse_issue.html",
    },
}


@role_workspace_bp.get("/")
@login_required
def my_workspace():
    """A simple, seven-stage entry point shown after every successful sign-in."""
    return render_template(
        "dashboard/workspace_hub.html",
        stages=[
            {"slug": slug, "number": item["number"], "title": item["title"], "subtitle": item["subtitle"]}
            for slug, item in STAGE_DASHBOARDS.items()
        ],
        workspace_role=user_role(),
    )


@role_workspace_bp.get("/stages/<stage_slug>")
@login_required
def stage_dashboard(stage_slug):
    """Render one of the seven independent, authenticated stage dashboards."""
    stage = STAGE_DASHBOARDS.get(stage_slug)
    if stage is None:
        abort(404)
    return render_template(stage["template"], stage=stage)


@role_workspace_bp.get("/<role>")
@login_required
def role(role):
    requested = normalize_role(role)
    actual = user_role()
    if requested != actual and actual != "admin":
        requested = actual
    setup = None
    if requested in ("company_admin", "supply_manager") and not getattr(current_user, "is_admin", False):
        setup = company_setup_snapshot()
    return render_template(
        WORKSPACE_TEMPLATES[requested],
        workspace_role=requested,
        workspace_kpis=workspace_kpis(requested),
        company_setup=setup,
    )


@role_workspace_bp.get("/api/kpis")
@login_required
def api_kpis():
    role = user_role()
    return jsonify({"role": role, "kpis": workspace_kpis(role)})
