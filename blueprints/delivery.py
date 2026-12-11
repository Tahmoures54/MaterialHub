from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, Delivery, DeliveryStatus, AccessLevel, PurchaseOrder, PurchaseOrderStatus, PurchaseOrderItem
from forms.material_forms import DeliveryForm
from flask_wtf.csrf import validate_csrf, CSRFError
from services.audit import record_domain_event
from utils import generate_next_delivery_id, parse_enum, tenant_query
import logging

logger = logging.getLogger(__name__)

delivery_bp = Blueprint("delivery", __name__, template_folder='templates')


def _company_deliveries():
    """Tenant-scoped delivery query. Admins remain scoped to their own company."""
    return tenant_query(Delivery, allow_admin=False)


@delivery_bp.route('/delivery_order')
@login_required
def delivery_order():
    logger.info("Accessing delivery order dashboard")
    return render_template('warehouse/delivery_order.html', mode='dashboard')


@delivery_bp.route('/get_deliveries')
@login_required
def get_deliveries():
    try:
        deliveries = _company_deliveries().order_by(Delivery.updated_at.desc()).all()
        logger.info("Fetched delivery records from database")
        return render_template('warehouse/delivery_order.html', mode='list', deliveries=deliveries)
    except Exception as e:
        logger.error(f"Error fetching deliveries: {e}")
        return render_template('errors/500.html'), 500


@delivery_bp.route('/create_delivery', methods=['GET', 'POST'])
@login_required
def create_delivery():
    if current_user.access_level not in (AccessLevel.delivery, AccessLevel.warehouse, AccessLevel.project_manager) and not current_user.is_admin:
        flash('You do not have permission to create deliveries.', 'danger')
        return redirect(url_for('delivery.delivery_order'))
    form = DeliveryForm()
    if form.validate_on_submit():
        try:
            po = tenant_query(PurchaseOrder).filter_by(id=form.order_id.data).first()
            if not po or po.status != PurchaseOrderStatus.issued:
                flash('Only an issued purchase order from your company can receive a delivery.', 'danger')
                return render_template('warehouse/delivery_order.html', mode='create', form=form), 400
            item = tenant_query(PurchaseOrderItem).filter_by(purchase_order_id=po.id).first()
            delivery = Delivery(
                company_id=current_user.company_id,
                order_id=po.id,
                material_id=item.material_id if item else None,
                user_id=current_user.id,
                delivery_id=generate_next_delivery_id(current_user.company_name),
                status=parse_enum(DeliveryStatus, form.status.data, DeliveryStatus.pending),
                remarks=form.remarks.data,
                company_name=current_user.company_name,
            )
            db.session.add(delivery)
            db.session.flush()
            record_domain_event(
                entity=delivery,
                tenant=po,
                action="delivery.created",
                after={
                    "delivery_id": delivery.delivery_id,
                    "purchase_order_id": po.id,
                    "status": delivery.status.value,
                    "material_id": delivery.material_id,
                },
            )
            db.session.commit()
            logger.info("Created new delivery")
            flash('Delivery created.', 'success')
            return redirect(url_for('delivery.delivery_order'))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error creating delivery: {e}")
            return render_template('errors/500.html'), 500
    return render_template('warehouse/delivery_order.html', mode='create', form=form)



@delivery_bp.route('/api/deliveries', methods=['POST'])
@login_required
def api_create_delivery():
    """Create a delivery against an issued, tenant-owned purchase order."""
    if current_user.access_level not in (AccessLevel.delivery, AccessLevel.warehouse, AccessLevel.project_manager) and not current_user.is_admin:
        return {"error": "Forbidden"}, 403
    try:
        data = request.get_json() or {}
        validate_csrf(data.get("csrf_token"))
        try:
            order_id = int(data.get("order_id") or 0)
        except (TypeError, ValueError):
            return {"error": "A valid purchase order is required"}, 400
        po = tenant_query(PurchaseOrder).filter_by(id=order_id).first()
        if not po:
            return {"error": "Purchase order not found"}, 404
        if po.status != PurchaseOrderStatus.issued:
            return {"error": "Delivery can only be created for an issued purchase order"}, 409
        raw_status = str(data.get("status") or DeliveryStatus.pending.value).strip().lower()
        try:
            status = DeliveryStatus(raw_status)
        except ValueError:
            return {"error": "Invalid delivery status"}, 400
        delivered_date = None
        if data.get("delivered_date"):
            from datetime import date
            delivered_date = date.fromisoformat(str(data["delivered_date"]))
        elif status == DeliveryStatus.delivered:
            from datetime import date
            delivered_date = date.today()
        remarks = str(data.get("remarks") or "")[:2000] or None
        requested_delivery_id = str(data.get("delivery_id") or "").strip()
        if requested_delivery_id:
            suffix = requested_delivery_id[4:] if requested_delivery_id.startswith("DLV-") else ""
            if len(suffix) < 4 or not suffix.isdigit():
                return {"error": "Delivery ID must use DLV- followed by at least four digits"}, 400
            existing = tenant_query(Delivery).filter_by(delivery_id=requested_delivery_id).first()
            if existing:
                if (
                    existing.order_id == po.id
                    and existing.status == status
                    and existing.delivered_date == delivered_date
                    and existing.remarks == remarks
                ):
                    return {"delivery": existing.to_dict(), "idempotent": True}, 200
                return {"error": "Delivery ID already exists with different data"}, 409
        item = tenant_query(PurchaseOrderItem).filter_by(purchase_order_id=po.id).first()
        delivery = Delivery(
            company_id=current_user.company_id,
            order_id=po.id,
            material_id=item.material_id if item else None,
            user_id=current_user.id,
            delivery_id=requested_delivery_id or generate_next_delivery_id(current_user.company_name),
            status=status,
            delivered_date=delivered_date,
            remarks=remarks,
            company_name=current_user.company_name,
        )
        db.session.add(delivery)
        db.session.flush()
        record_domain_event(
            entity=delivery,
            tenant=po,
            action="delivery.created",
            after={
                "delivery_id": delivery.delivery_id,
                "purchase_order_id": po.id,
                "status": delivery.status.value,
                "material_id": delivery.material_id,
                "delivered_date": delivered_date.isoformat() if delivered_date else None,
            },
        )
        db.session.commit()
        return {"delivery": delivery.to_dict()}, 201
    except CSRFError:
        db.session.rollback()
        return {"error": "Invalid CSRF token"}, 403
    except (ValueError, TypeError):
        db.session.rollback()
        return {"error": "Invalid delivery data"}, 400
    except Exception:
        db.session.rollback()
        logger.exception("API delivery creation failed")
        return {"error": "Failed to create delivery"}, 500
