from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import ContactInquiry, CompanyRegistry
from extensions import db
from services.sales_notifications import send_sales_inquiry_notification

growth_bp = Blueprint("growth", __name__)


@growth_bp.get("/demo")
def demo():
    """Compatibility redirect to the integrated public workflow preview."""
    return redirect(url_for("index", _anchor="sample-workflow"))


@growth_bp.get("/pricing")
@login_required
def pricing():
    """Show subscription options only to the verified administrator of a company."""
    company = None
    if current_user.company_id:
        company = CompanyRegistry.query.filter_by(id=current_user.company_id).first()
    if (
        not current_user.is_company_admin
        or company is None
        or company.admin_user_id != current_user.id
    ):
        flash("Only your company administrator can view and manage subscription plans.", "warning")
        return redirect(url_for("growth.subscription_required"))

    status = (current_user.subscription_status or "trial").strip().lower()
    status_labels = {
        "trial": "Free trial",
        "active": "Active subscription",
        "past_due": "Payment pending",
        "cancelled": "Cancelled",
        "expired": "Expired",
    }
    if status == "trial" and current_user.trial_ends_at and not current_user.trial_active:
        status_label = "Trial ended"
    elif status == "trial" and not current_user.trial_ends_at:
        status_label = "Trial setup pending"
    else:
        status_label = status_labels.get(status, status.replace("_", " ").title())

    plan = (current_user.subscription_plan or "trial").strip().lower()
    plan_label = "Free Trial" if plan == "trial" else plan.replace("_", " ").title()
    return render_template(
        "marketing/pricing.html",
        subscription_status_label=status_label,
        subscription_plan_label=plan_label,
        trial_days_remaining=current_user.trial_days_remaining,
        trial_ends_at=current_user.trial_ends_at,
    )

@growth_bp.get("/subscription-required")
@login_required
def subscription_required():
    """Explain to company members that only their administrator manages plans."""
    return render_template("marketing/subscription_required.html")


@growth_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        company = (request.form.get("company") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not email:
            flash("Please provide your name and work email.", "danger")
            return render_template("marketing/contact.html")
        if len(name) > 120 or len(email) > 254 or len(company) > 160 or len(message) > 4000:
            flash("Please keep the form fields within the allowed limits.", "danger")
            return render_template("marketing/contact.html")
        inquiry = ContactInquiry(
            name=name,
            email=email,
            company=company or None,
            message=message or None,
            source="website",
        )
        db.session.add(inquiry)
        db.session.commit()
        # Persist first; email is best-effort and must never break the public form.
        send_sales_inquiry_notification(inquiry)
        flash("Thank you. Your demo request has been received.", "success")
        return redirect(url_for("growth.contact"))
    return render_template("marketing/contact.html")
