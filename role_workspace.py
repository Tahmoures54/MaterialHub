from flask import Blueprint, render_template, redirect, url_for, abort, request
from flask_login import current_user, login_required
from datetime import date, datetime, time, timedelta
from models import ApprovalStatus, CompanyRegistry, Delivery, DeliveryStatus, InspectionStatus, MaterialRequisition, QualityControl, User, DomainAuditEvent, Tender, TenderStatus, PurchaseOrder, PurchaseOrderStatus, GoodsReceiptLine, WarehouseInventory
from utils import tenant_query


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


STAGE_DASHBOARDS = {
    "material-coding": {
        "number": "01", "short_title": "Coding", "icon": "fas fa-barcode", "accent": "#0e8790",
        "owner": "Material Control", "outcome": "A trusted, reusable material catalogue",
        "title": "Material Coding System",
        "subtitle": "Establish one consistent material language across projects, engineering teams and suppliers.",
        "purpose": "Find standard materials, review technical attributes and add items to your company library. Consistent coding reduces duplicate descriptions and makes every downstream transaction easier to trace.",
        "checkpoints": ["Search the shared material library before creating a new item.", "Verify descriptions, units and technical attributes.", "Flag certificate, inspection, heat-number and traceability requirements in the material profile."],
        "quality_checkpoint": "Set material criticality, applicable standards, required certificates, inspection level and traceability controls before the item is used in a project.",
        "actions": [
            {"label": "Open Material Catalogue", "endpoint": "material_master.catalog", "description": "Browse, search and manage coded materials.", "icon": "fas fa-cubes"},
        ],
        "template": "dashboard/stages/material_coding.html",
    },
    "engineering-demand": {
        "number": "02", "short_title": "Demand", "icon": "fas fa-drafting-compass", "accent": "#3976b9",
        "owner": "Engineering", "outcome": "A clear, quantified project material demand",
        "title": "Engineering Demand",
        "subtitle": "Translate drawings, specifications and engineering scope into a structured material demand.",
        "purpose": "Prepare the material scope and supporting information before formal requisition and procurement. Keep quantities, specifications, project references and required dates clear for downstream teams.",
        "checkpoints": ["Reference the approved material code and technical specification.", "Record required quantities, units and need-by dates.", "Define measurable acceptance criteria and identify tests or certificates required for this demand."],
        "quality_checkpoint": "Engineering defines technical acceptance criteria; QC advises on inspection scope for critical or regulated materials.",
        "actions": [
            {"label": "Open Material Requisitions", "endpoint": "material_requisitions.material_requisitions", "description": "Continue from engineering demand to a formal MR.", "icon": "fas fa-file-alt"},
        ],
        "template": "dashboard/stages/engineering_demand.html",
    },
    "material-requisition": {
        "number": "03", "short_title": "MR", "icon": "fas fa-clipboard-list", "accent": "#6b69b4",
        "owner": "Engineering & Materials", "outcome": "An approved, procurement-ready MR",
        "title": "Material Requisition (MR)",
        "subtitle": "Create, import, review and track formal material requisitions with clear accountability.",
        "purpose": "Keep quantities, required dates, priorities and approval status visible to the responsible teams. The MR is the controlled hand-off from engineering demand into sourcing and purchasing.",
        "checkpoints": ["Validate quantities, units and required-on-site dates.", "Attach the relevant technical documents and references.", "Capture inspection, test, certificate, MTC and traceability requirements in the MR."],
        "quality_checkpoint": "When the material profile requires inspection or certificates, QC must review the MR requirements before the tender or PO can proceed.",
        "actions": [
            {"label": "Manage Material Requisitions", "endpoint": "material_requisitions.material_requisitions", "description": "Open the MR register and requisition workflow.", "icon": "fas fa-tasks"},
        ],
        "template": "dashboard/stages/material_requisition.html",
    },
    "technical-review-po": {
        "number": "04", "short_title": "Purchase", "icon": "fas fa-file-signature", "accent": "#b77932",
        "owner": "Procurement", "outcome": "Technically aligned purchase commitments",
        "title": "Technical Review & Purchase Orders",
        "subtitle": "Move approved demand through technical review, supplier selection and purchase-order control.",
        "purpose": "Coordinate technical clarifications, tendering, supplier selection and purchase orders. Maintain a traceable link between what the project needs and what has been commercially committed.",
        "checkpoints": ["Close technical clarifications before award.", "Compare supplier offers against the approved scope.", "Confirm supplier quality capability, ITP, quality clauses, certificates and inspection/witness points before PO award."],
        "quality_checkpoint": "QC reviews supplier quality capability, ITP, document submittals and source-inspection/FAT requirements before award. A pending or failed QC review blocks tendering and PO issue.",
        "actions": [
            {"label": "Purchase Orders", "endpoint": "purchase_order.purchase_order", "description": "Open the purchase-order workspace.", "icon": "fas fa-file-invoice"},
            {"label": "Tenders & Supplier Bids", "endpoint": "purchase_order.manage_tenders", "description": "Review sourcing events and supplier bids.", "icon": "fas fa-gavel"},
            {"label": "PO Register", "endpoint": "purchase_order.get_purchase_orders", "description": "Track issued and pending purchase orders.", "icon": "fas fa-table-list"},
        ],
        "template": "dashboard/stages/technical_review_po.html",
    },
    "delivery": {
        "number": "05", "short_title": "Delivery", "icon": "fas fa-truck", "accent": "#168a78",
        "owner": "Procurement & Logistics", "outcome": "Visible shipment status and delivery dates",
        "title": "Delivery",
        "subtitle": "Track dispatches, shipments, expected dates and delivery exceptions from supplier to site.",
        "purpose": "Give procurement, logistics and the receiving team a shared view of material movement. Identify delays early and keep expected delivery dates aligned with project priorities.",
        "checkpoints": ["Record dispatch and shipment references.", "Monitor expected dates and partial deliveries.", "Track source inspection, witness points, FAT evidence and release-to-ship where required."],
        "quality_checkpoint": "QC performs risk-based source surveillance and verifies required inspection records before shipment release; Procurement coordinates supplier access and schedule.",
        "actions": [
            {"label": "Delivery Overview", "endpoint": "delivery.delivery_order", "description": "Open the delivery workspace.", "icon": "fas fa-route"},
            {"label": "Track Deliveries", "endpoint": "delivery.get_deliveries", "description": "Review shipment records and status.", "icon": "fas fa-truck"},
            {"label": "Record a Delivery", "endpoint": "delivery.create_delivery", "description": "Register a new delivery event.", "icon": "fas fa-plus-circle"},
        ],
        "template": "dashboard/stages/delivery.html",
    },
    "receiving-qc": {
        "number": "06", "short_title": "Receive & QC", "icon": "fas fa-clipboard-check", "accent": "#3985a8",
        "owner": "Warehouse & Quality", "outcome": "Verified receipts and inspection results",
        "title": "Receiving & Quality Control",
        "subtitle": "Verify delivered quantities, record receipt documents and inspect material quality.",
        "purpose": "Connect packing lists and goods receipts with inspection results and non-conformance handling. Make accepted, rejected and pending-inspection quantities visible before stock is issued.",
        "checkpoints": ["Match received quantities against delivery documents.", "Verify identity, condition, dimensions, heat/serial traceability and required certificates.", "Record inspection results, NCRs and accepted/rejected/quarantined quantities."],
        "quality_checkpoint": "QC records the receiving inspection and disposition. Pending or rejected quantities remain quarantined and unavailable to issue.",
        "actions": [
            {"label": "Goods Receiving", "endpoint": "warehouse.warehouse_operations", "description": "Open receiving and goods-receipt operations.", "icon": "fas fa-dolly"},
            {"label": "Quality Control", "endpoint": "quality_control.quality_control", "description": "Review inspections and quality records.", "icon": "fas fa-shield-alt"},
        ],
        "template": "dashboard/stages/receiving_qc.html",
    },
    "warehouse-issue": {
        "number": "07", "short_title": "Warehouse", "icon": "fas fa-warehouse", "accent": "#7a6ab1",
        "owner": "Warehouse", "outcome": "Accurate stock balances and traceable issues",
        "title": "Warehouse & Issue",
        "subtitle": "Control available stock, storage locations, traceability and material issue to the project.",
        "purpose": "Maintain an accurate inventory balance and record every receipt, location change, transfer and issue. Preserve traceability from received material to the team or work package that consumes it.",
        "checkpoints": ["Keep stock locations and available balances current.", "Issue only accepted and released quantities against an authorized project need.", "Preserve batch, heat, serial and certificate traceability through storage and issue."],
        "quality_checkpoint": "Warehouse must not issue quarantined, rejected or pending-inspection quantities. QC disposition and material traceability remain attached to the stock record.",
        "actions": [
            {"label": "Warehouse Operations", "endpoint": "warehouse.warehouse_operations", "description": "Receive, locate, transfer and issue materials.", "icon": "fas fa-cubes"},
            {"label": "Warehouse Reports", "endpoint": "warehouse.warehouse_reports", "description": "Review stock and warehouse activity reports.", "icon": "fas fa-chart-bar"},
        ],
        "template": "dashboard/stages/warehouse_issue.html",
    },
}


# All stages remain visible for process context; only the owning roles receive
# operational links. The destination endpoints continue to enforce their own
# server-side authorization and tenant boundaries.
STAGE_ROLE_ACCESS = {
    "material-coding": {"company_admin", "admin", "engineering", "procurement", "warehouse"},
    "engineering-demand": {"company_admin", "admin", "project_manager", "engineering"},
    "material-requisition": {"company_admin", "admin", "project_manager", "engineering", "procurement", "quality"},
    "technical-review-po": {"company_admin", "admin", "project_manager", "procurement", "quality"},
    "delivery": {"company_admin", "admin", "project_manager", "procurement", "delivery"},
    "receiving-qc": {"company_admin", "admin", "quality", "warehouse"},
    "warehouse-issue": {"company_admin", "admin", "warehouse"},
}


def _stage_navigation():
    return [
        {
            "slug": slug,
            "number": item["number"],
            "short_title": item["short_title"],
            "title": item["title"],
            "subtitle": item["subtitle"],
            "icon": item["icon"],
            "accent": item["accent"],
            "owner": item["owner"],
        }
        for slug, item in STAGE_DASHBOARDS.items()
    ]


def _workspace_actions(role_name):
    """Return only the actions that are useful to the signed-in operational role."""
    action_sets = {
        "company_admin": [
            ("Create / Review Material Requests", "Prepare, review and follow up material requisitions.", "material_requisitions.material_requisitions", "fa-clipboard-list"),
            ("Purchase Orders", "Review purchasing activity and committed orders.", "purchase_order.purchase_order", "fa-file-invoice"),
            ("Tenders & Supplier Bids", "Manage sourcing requests and compare supplier responses.", "purchase_order.manage_tenders", "fa-gavel"),
            ("Delivery Tracking", "Follow shipments, expected dates and delivery exceptions.", "delivery.get_deliveries", "fa-truck"),
            ("Warehouse Operations", "Handle receipts, stock movements and material issues.", "warehouse.warehouse_operations", "fa-warehouse"),
            ("Audit Trail", "Review the company’s material, procurement and QC decisions with actor and timestamp.", "role_workspace.audit_log", "fa-clipboard-check"),
        ],
        "project_manager": [
            ("Material Requisitions", "Create and track the material requests needed by your project.", "material_requisitions.material_requisitions", "fa-clipboard-list"),
            ("Purchase Orders", "Check purchasing progress and order commitments.", "purchase_order.purchase_order", "fa-file-invoice"),
            ("Delivery Tracking", "See delivery progress and follow up on delays.", "delivery.get_deliveries", "fa-truck"),
        ],
        "engineering": [
            ("Material Requisitions", "Create, import and track engineering material requests.", "material_requisitions.material_requisitions", "fa-clipboard-list"),
            ("Material Marketplace", "Find available materials and suppliers when preparing a request.", "material_marketplace", "fa-search"),
        ],
        "procurement": [
            ("Purchase Orders", "Create and manage purchase orders.", "purchase_order.purchase_order", "fa-file-invoice"),
            ("Tenders & Supplier Bids", "Issue sourcing requests and review supplier offers.", "purchase_order.manage_tenders", "fa-gavel"),
            ("Delivery Tracking", "Monitor supplier dispatches and expected deliveries.", "delivery.get_deliveries", "fa-truck"),
            ("Material Requisitions", "Review incoming material requirements.", "material_requisitions.material_requisitions", "fa-clipboard-list"),
        ],
        "delivery": [
            ("Delivery Overview", "Record deliveries and monitor shipment progress.", "delivery.delivery_order", "fa-truck"),
            ("Track Deliveries", "Review delivery records and exceptions.", "delivery.get_deliveries", "fa-route"),
        ],
        "quality": [
            ("Pre-purchase QC Reviews", "Review material quality requirements before tendering and purchase-order award.", "quality_control.material_requisition_reviews", "fa-clipboard-check"),
            ("Quality Inspections", "Review inspections and record quality-control results.", "quality_control.quality_control", "fa-clipboard-check"),
            ("Goods Receiving", "Coordinate incoming goods receipts with warehouse.", "warehouse.warehouse_operations", "fa-dolly"),
        ],
        "warehouse": [
            ("Warehouse Operations", "Receive, locate, transfer and issue project materials.", "warehouse.warehouse_operations", "fa-warehouse"),
            ("Warehouse Reports", "Review inventory balances and warehouse activity.", "warehouse.warehouse_reports", "fa-chart-bar"),
        ],
        "supplier": [
            ("Supplier Workspace", "Manage your material listings and supplier activity.", "supplier.supplier_dashboard", "fa-store"),
            ("Material Marketplace", "Review the public marketplace for material opportunities.", "material_marketplace", "fa-search"),
            ("Open Tenders", "Review project requests and submit supplier offers.", "tender", "fa-gavel"),
        ],
        "supply_manager": [
            ("Supplier Workspace", "Manage your material listings and supplier activity.", "supplier.supplier_dashboard", "fa-store"),
            ("Material Marketplace", "Review the public marketplace for material opportunities.", "material_marketplace", "fa-search"),
            ("Open Tenders", "Review project requests and submit supplier offers.", "tender", "fa-gavel"),
        ],
        "admin": [
            ("Material Requisitions", "Open the operational request register.", "material_requisitions.material_requisitions", "fa-clipboard-list"),
            ("Purchase Orders", "Review purchasing activity.", "purchase_order.purchase_order", "fa-file-invoice"),
        ],
    }
    selected = action_sets.get(role_name, action_sets["project_manager"])
    return [
        {"label": label, "description": description, "url": url_for(endpoint), "icon": icon}
        for label, description, endpoint, icon in selected
    ]


@role_workspace_bp.get("/")
@login_required
def my_workspace():
    """A focused, role-aware action center shown after sign-in."""
    role_name = user_role()
    role_labels = {
        "company_admin": "Company Admin",
        "project_manager": "Project Manager",
        "engineering": "Engineering",
        "procurement": "Procurement",
        "delivery": "Delivery & Logistics",
        "quality": "Quality Control",
        "warehouse": "Warehouse",
        "supplier": "Supplier",
        "supply_manager": "Supplier Admin",
        "admin": "Platform Admin",
    }
    is_company_admin = bool(getattr(current_user, "is_company_admin", False))
    company_team_count = tenant_query(User).count() if is_company_admin else 0

    # Keep the hub actionable: each role sees only the operational queues it owns.
    # Every query starts from tenant_query so counts cannot leak another company's work.
    operational_queues = []
    if role_name in {"company_admin", "project_manager", "engineering", "procurement"}:
        pending_mrs = tenant_query(MaterialRequisition).filter(
            MaterialRequisition.status == ApprovalStatus.pending
        ).count()
        operational_queues.append({
            "title": "Material requisitions awaiting approval",
            "description": "Review pending material requests and move approved demand forward.",
            "count": pending_mrs,
            "url": url_for("material_requisitions.material_requisitions"),
        })
    if role_name in {"company_admin", "quality"}:
        pending_qc = tenant_query(MaterialRequisition).filter(
            MaterialRequisition.quality_status == "pending"
        ).count()
        operational_queues.append({
            "title": "Pre-purchase QC reviews",
            "description": "Complete quality review before tendering or purchase-order award.",
            "count": pending_qc,
            "url": url_for("quality_control.material_requisition_reviews"),
        })
    if role_name in {"company_admin", "delivery", "procurement"}:
        delayed_deliveries = tenant_query(Delivery).filter(
            Delivery.status == DeliveryStatus.delayed
        ).count()
        operational_queues.append({
            "title": "Delayed deliveries",
            "description": "Review shipment exceptions and coordinate recovery actions.",
            "count": delayed_deliveries,
            "url": url_for("delivery.get_deliveries"),
        })

    if role_name in {"company_admin", "procurement"}:
        open_tenders = tenant_query(Tender).filter(Tender.status == TenderStatus.open).count()
        pending_pos = tenant_query(PurchaseOrder).filter(
            PurchaseOrder.status == PurchaseOrderStatus.pending
        ).count()
        operational_queues.extend([
            {
                "title": "Open tenders",
                "description": "Monitor sourcing events awaiting supplier bids and award decisions.",
                "count": open_tenders,
                "url": url_for("purchase_order.manage_tenders"),
            },
            {
                "title": "Purchase orders awaiting release",
                "description": "Review pending orders and complete the controlled release step.",
                "count": pending_pos,
                "url": url_for("purchase_order.purchase_order"),
            },
        ])

    if role_name in {"company_admin", "warehouse", "quality"}:
        pending_receipts = tenant_query(GoodsReceiptLine).filter(
            GoodsReceiptLine.inspection_status == InspectionStatus.pending.value
        ).count()
        operational_queues.append({
            "title": "Goods receipt lines awaiting QC",
            "description": "Coordinate receiving inspection and release of quarantined material.",
            "count": pending_receipts,
            "url": url_for("quality_control.quality_control") if role_name == "quality" else url_for("warehouse.warehouse"),
        })

    if role_name in {"company_admin", "warehouse"}:
        available_inventory = tenant_query(WarehouseInventory).filter(
            WarehouseInventory.available_qty > 0
        ).count()
        operational_queues.append({
            "title": "Inventory available for issue",
            "description": "Review available stock and process authorized warehouse issues.",
            "count": available_inventory,
            "url": url_for("warehouse.warehouse"),
        })

    if role_name == "quality":
        pending_inspections = tenant_query(QualityControl).filter(
            QualityControl.status == InspectionStatus.pending
        ).count()
        operational_queues.append({
            "title": "Quality inspections awaiting action",
            "description": "Review source and receiving inspection records before material release.",
            "count": pending_inspections,
            "url": url_for("quality_control.quality_control"),
        })

    plan_key = str(getattr(current_user, "subscription_plan", "trial") or "trial").strip().lower()
    plan_labels = {
        "trial": "45-Day Free Trial",
        "free": "Free Plan",
        "starter": "Starter",
        "professional": "Professional",
        "business": "Business",
        "enterprise": "Enterprise",
    }
    workspace_plan_label = plan_labels.get(plan_key, plan_key.replace("_", " ").title())
    subscription_status = str(getattr(current_user, "subscription_status", "trial") or "trial").strip().lower()
    workspace_plan_status = {
        "active": "Active",
        "trial": "Trial",
        "past_due": "Payment due",
        "cancelled": "Cancelled",
        "expired": "Expired",
        "suspended": "Suspended",
    }.get(subscription_status, subscription_status.replace("_", " ").title())
    workspace_trial_days_remaining = None
    if subscription_status == "trial":
        try:
            workspace_trial_days_remaining = max(int(current_user.trial_days_remaining()), 0)
        except (AttributeError, TypeError, ValueError):
            workspace_trial_days_remaining = None

    return render_template(
        "dashboard/workspace_hub.html",
        workspace_role=role_name,
        workspace_role_label=role_labels.get(role_name, "Project Team"),
        workspace_actions=_workspace_actions(role_name),
        all_stages=_stage_navigation(),
        workspace_plan_label=workspace_plan_label,
        workspace_plan_status=workspace_plan_status,
        workspace_trial_days_remaining=workspace_trial_days_remaining,
        is_company_admin=is_company_admin,
        company_team_count=company_team_count,
        operational_queues=operational_queues,
    )


@role_workspace_bp.get("/audit-log")
@login_required
def audit_log():
    """Read-only, filterable and paginated audit history for the Company Admin."""
    if not getattr(current_user, "is_company_admin", False):
        abort(403)

    try:
        page = max(int(request.args.get("page", 1)), 1)
        per_page = min(max(int(request.args.get("per_page", 25)), 10), 100)
        actor_id = int(request.args["actor_user_id"]) if request.args.get("actor_user_id") else None
    except (TypeError, ValueError):
        abort(400)

    action = (request.args.get("action") or "").strip()[:100]
    entity_type = (request.args.get("entity_type") or "").strip()[:80]
    from_value = (request.args.get("from_date") or "").strip()
    to_value = (request.args.get("to_date") or "").strip()

    query = tenant_query(DomainAuditEvent)
    if actor_id is not None:
        # Reject unknown/cross-tenant actors without disclosing whether they exist.
        actor = tenant_query(User).filter_by(id=actor_id).first()
        if not actor:
            query = query.filter(DomainAuditEvent.id == -1)
        else:
            query = query.filter(DomainAuditEvent.actor_user_id == actor_id)
    if action:
        query = query.filter(DomainAuditEvent.action == action)
    if entity_type:
        query = query.filter(DomainAuditEvent.entity_type == entity_type)
    try:
        if from_value:
            start_date = date.fromisoformat(from_value)
            query = query.filter(DomainAuditEvent.created_at >= datetime.combine(start_date, time.min))
        if to_value:
            end_date = date.fromisoformat(to_value) + timedelta(days=1)
            query = query.filter(DomainAuditEvent.created_at < datetime.combine(end_date, time.min))
    except ValueError:
        abort(400)

    pagination = query.order_by(
        DomainAuditEvent.created_at.desc(), DomainAuditEvent.id.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    events = pagination.items
    actor_ids = {row.actor_user_id for row in events if row.actor_user_id is not None}
    actors = {
        user.id: user.full_name
        for user in tenant_query(User).filter(User.id.in_(actor_ids)).all()
    } if actor_ids else {}
    audit_users = tenant_query(User).order_by(User.full_name.asc()).all()
    filters = {
        "actor_user_id": actor_id or "",
        "action": action,
        "entity_type": entity_type,
        "from_date": from_value,
        "to_date": to_value,
    }
    return render_template(
        "dashboard/audit_log.html",
        audit_events=events,
        audit_actors=actors,
        audit_users=audit_users,
        audit_pagination=pagination,
        audit_limit=per_page,
        audit_filters=filters,
    )


@role_workspace_bp.get("/stages/<stage_slug>")
@login_required
def stage_dashboard(stage_slug):
    """Render one of the seven independent, authenticated operational dashboards."""
    stage_data = STAGE_DASHBOARDS.get(stage_slug)
    if stage_data is None:
        abort(404)

    stages = _stage_navigation()
    stage_index = next(index for index, item in enumerate(stages) if item["slug"] == stage_slug)
    stage = dict(stage_data)
    stage["slug"] = stage_slug
    role_name = user_role()
    allowed_roles = STAGE_ROLE_ACCESS.get(stage_slug, set())
    can_operate_stage = role_name in allowed_roles
    stage["actions"] = list(stage_data["actions"]) if can_operate_stage else []
    return render_template(
        stage["template"],
        stage=stage,
        all_stages=stages,
        next_stage=stages[stage_index + 1] if stage_index + 1 < len(stages) else None,
    )


@role_workspace_bp.get("/<role>")
@login_required
def role(role):
    """Legacy role-dashboard URLs now resolve to the single seven-stage hub."""
    return redirect(url_for("role_workspace.my_workspace"))
