from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from models import User, ContactInquiry, CompanyDeletionRequest, db
from datetime import datetime
import pytz

admin_bp = Blueprint("admin", __name__)

@admin_bp.route('/admin', methods=['GET'])
@login_required
def admin():
    if not current_user.is_admin:
        flash('Administrator access is required.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))
    users = User.query.order_by(User.company_name.asc(), User.full_name.asc()).all()
    return render_template('admin/admin.html', users=users)


@admin_bp.route('/inquiries', methods=['GET'])
@login_required
def inquiries():
    if not current_user.is_admin:
        flash('Administrator access is required.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))
    inquiries = ContactInquiry.query.order_by(ContactInquiry.created_at.desc()).limit(100).all()
    return render_template('admin/inquiries.html', inquiries=inquiries)


@admin_bp.route('/admin/company-deletion-requests', methods=['GET'])
@login_required
def company_deletion_requests():
    if not current_user.is_admin:
        flash('Platform Super Admin access is required.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))
    requests = CompanyDeletionRequest.query.order_by(
        CompanyDeletionRequest.created_at.desc()
    ).limit(200).all()
    return render_template('admin/company_deletion_requests.html', requests=requests)


@admin_bp.route('/admin/company-deletion-requests/<int:request_id>/review', methods=['POST'])
@login_required
def review_company_deletion_request(request_id):
    if not current_user.is_admin:
        flash('Platform Super Admin access is required.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    deletion_request = CompanyDeletionRequest.query.get_or_404(request_id)
    if deletion_request.status != 'pending':
        flash('This company deletion request has already been reviewed.', 'warning')
        return redirect(url_for('admin.company_deletion_requests'))

    decision = (request.form.get('decision') or '').strip().lower()
    if decision not in {'approved', 'rejected'}:
        flash('Choose a valid review decision.', 'danger')
        return redirect(url_for('admin.company_deletion_requests'))

    deletion_request.status = decision
    deletion_request.reviewed_by_user_id = current_user.id
    deletion_request.reviewed_at = datetime.now(pytz.UTC)
    deletion_request.review_note = (request.form.get('review_note') or '').strip()[:2000] or None
    db.session.commit()
    flash(
        'Request approved. Tenant data has NOT been deleted; fulfillment requires the separate verified deletion operation.'
        if decision == 'approved' else 'Company deletion request rejected.',
        'success' if decision == 'approved' else 'info'
    )
    return redirect(url_for('admin.company_deletion_requests'))
