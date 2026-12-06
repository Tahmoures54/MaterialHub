from flask import Blueprint, render_template, request, redirect, url_for, flash
from models import ContactInquiry
from extensions import db
from services.sales_notifications import send_sales_inquiry_notification

growth_bp = Blueprint("growth", __name__)


@growth_bp.get("/demo")
def demo():
    """Compatibility redirect to the integrated public workflow preview."""
    return redirect(url_for("index", _anchor="sample-workflow"))


@growth_bp.get("/pricing")
def pricing():
    """Compatibility redirect to the pricing section on the public homepage."""
    return redirect(url_for("index", _anchor="pricing"))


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
