from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, make_response
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from models import db, User, AccessLevel, CompanyRegistry, CompanyDeletionRequest, CompanyAdminAuditEvent
from utils import tenant_query
from forms.user_forms import AddUserForm
import pyotp
import qrcode
from io import BytesIO
import base64
import logging
from datetime import datetime

project_dashboard_bp = Blueprint('project_dashboard', __name__, template_folder='templates')
logger = logging.getLogger(__name__)


def _can_manage_company_team():
    """Only the registry-assigned administrator can manage this tenant\x27s team."""
    if not getattr(current_user, "is_company_admin", False) or not current_user.company_id:
        return False
    company = CompanyRegistry.query.filter_by(id=current_user.company_id).first()
    return bool(company and company.admin_user_id == current_user.id)


def _same_company(user):
    tenant_id = getattr(current_user, "company_id", None)
    user_tenant_id = getattr(user, "company_id", None)
    if tenant_id is not None:
        return user_tenant_id == tenant_id
    return user.company_name == current_user.company_name

def generate_qr_code(totp_uri):
    """Generate QR code for TOTP URI as base64 string."""
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(totp_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    qr_code = base64.b64encode(buffered.getvalue()).decode('utf-8')
    buffered.close()
    return qr_code

@project_dashboard_bp.route('/team', methods=['GET', 'POST'])
@login_required
def dashboard():
    """Company Admin's focused team and access-management page."""
    if not _can_manage_company_team():
        abort(403)

    add_user_form = AddUserForm()
    qr_code = None

    if request.method == 'POST':
        if 'add_user' not in request.form or not add_user_form.validate_on_submit():
            for field, errors in add_user_form.errors.items():
                for error in errors:
                    flash(f"Error in {field}: {error}", 'danger')
        else:
            company = CompanyRegistry.query.filter_by(id=current_user.company_id).first()
            if company is None or company.admin_user_id != current_user.id:
                abort(403)
            try:
                totp_secret = pyotp.random_base32()
                totp_uri = pyotp.totp.TOTP(totp_secret).provisioning_uri(
                    name=add_user_form.new_email.data,
                    issuer_name="MaterialHub"
                )
                qr_code = generate_qr_code(totp_uri)
                new_user = User(
                    full_name=add_user_form.new_full_name.data.strip(),
                    company_email=add_user_form.new_email.data.strip().lower(),
                    company_phone=add_user_form.new_phone.data or None,
                    company_name=current_user.company_name,
                    company_id=current_user.company_id,
                    company_address=current_user.company_address,
                    country=current_user.country,
                    access_level=AccessLevel[add_user_form.new_access_level.data],
                    totp_secret=User.encrypt_totp_secret(totp_secret),
                    qr_code_base64=None,
                    totp_confirmed=True,
                    is_admin=False,
                    is_company_admin=False,
                    store_name=None,
                    project_id=None,
                    trial_started_at=current_user.trial_started_at,
                    trial_ends_at=current_user.trial_ends_at,
                    subscription_plan=current_user.subscription_plan,
                    subscription_status=current_user.subscription_status,
                )
                db.session.add(new_user)
                db.session.commit()
                logger.info(
                    "Team member created (user_id=%s, role=%s, company_id=%s, by_user_id=%s)",
                    new_user.id, new_user.access_level.value, current_user.company_id, current_user.id
                )
                flash("Team member added. Share the one-time authenticator QR code with them securely.", "success")
            except IntegrityError as exc:
                qr_code = None
                db.session.rollback()
                logger.warning("Failed to add team member (%s)", type(exc).__name__)
                if 'company_email' in str(exc).lower():
                    flash('This email is already registered.', 'danger')
                elif 'company_phone' in str(exc).lower():
                    flash('This phone number is already in use.', 'danger')
                else:
                    flash('A database error occurred. Please try again.', 'danger')
            except ValueError as exc:
                qr_code = None
                db.session.rollback()
                logger.warning("Team member validation failed (%s)", type(exc).__name__)
                flash(f"Invalid input: {exc}", 'danger')
            except Exception:
                qr_code = None
                db.session.rollback()
                logger.exception("Unexpected error adding a team member")
                flash('An unexpected error occurred. Please try again.', 'danger')

    company_team = tenant_query(User).order_by(User.id.asc()).all()
    response = make_response(render_template(
        'dashboard/company_team.html',
        add_user_form=add_user_form,
        company_team=company_team,
        team_role_choices=add_user_form.new_access_level.choices,
        qr_code=qr_code,
        current_year=datetime.now().year,
    ))
    if qr_code:
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@project_dashboard_bp.route('/dashboard', methods=['GET'])
@login_required
def legacy_dashboard():
    """Retire the old complex dashboard URL without breaking saved bookmarks."""
    destination = (
        url_for('project_dashboard.dashboard')
        if _can_manage_company_team()
        else url_for('role_workspace.my_workspace')
    )
    return redirect(destination)

@project_dashboard_bp.route('/edit_user', methods=['POST'])
@login_required
def edit_user():
    """Handle editing a team member."""
    if not _can_manage_company_team():
        flash('Company administrator access is required.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    user_id = request.form.get('user_id')
    user = tenant_query(User).filter_by(id=user_id).first_or_404()
    
    if not _same_company(user):
        flash('You can only edit users from your company.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    if user.is_company_admin or user.id == current_user.id:
        flash('Company Admin accounts cannot be edited through team-member management.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    form = AddUserForm()
    if form.validate_on_submit():
        try:
            user.full_name = form.new_full_name.data
            user.company_email = form.new_email.data
            user.company_phone = form.new_phone.data
            user.access_level = AccessLevel[form.new_access_level.data]
            db.session.commit()
            logger.info(f"Team member updated: {user.company_email} by {current_user.company_email} (ID: {current_user.id}, IP: {request.remote_addr})")
            flash('Team member updated successfully.', 'success')
        except IntegrityError as e:
            db.session.rollback()
            logger.warning(f"Failed to update team member: {str(e)} (IP: {request.remote_addr})")
            if 'company_email' in str(e).lower():
                flash('This email is already registered.', 'danger')
            elif 'company_phone' in str(e).lower():
                flash('This phone number is already in use.', 'danger')
            else:
                flash('A database error occurred. Please try again.', 'danger')
        except ValueError as e:
            db.session.rollback()
            logger.warning(f"Validation error updating team member: {str(e)} (IP: {request.remote_addr})")
            flash(f"Invalid input: {str(e)}", 'danger')
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error updating team member: {str(e)} (IP: {request.remote_addr})")
            flash('An unexpected error occurred. Please try again.', 'danger')
    else:
        for field, errors in form.errors.items():
            for error in errors:
                flash(f"Error in {field}: {error}", 'danger')

    return redirect(url_for('project_dashboard.dashboard'))


@project_dashboard_bp.route('/update_role', methods=['POST'])
@login_required
def update_role():
    """Update an operational team member's department role within the current company."""
    if not _can_manage_company_team():
        flash('Company administrator access is required.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    member = tenant_query(User).filter_by(id=request.form.get('user_id')).first_or_404()
    if member.id == current_user.id or member.is_company_admin:
        flash('The Company Admin role cannot be changed here.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    allowed_roles = {
        AccessLevel.engineering,
        AccessLevel.purchase,
        AccessLevel.delivery,
        AccessLevel.quality,
        AccessLevel.warehouse,
    }
    try:
        selected_role = AccessLevel(request.form.get('role', ''))
        if selected_role not in allowed_roles:
            raise ValueError('Unsupported department role')
        member.access_level = selected_role
        db.session.commit()
        logger.info(
            "Team role changed (member_id=%s, role=%s, by_user_id=%s)",
            member.id, selected_role.value, current_user.id
        )
        flash('Team member role updated.', 'success')
    except ValueError:
        db.session.rollback()
        flash('Choose a valid department role.', 'danger')
    return redirect(url_for('project_dashboard.dashboard'))


@project_dashboard_bp.route('/delete_user', methods=['POST'])
@login_required
def delete_user():
    """Handle deleting a team member."""
    if not _can_manage_company_team():
        flash('Company administrator access is required.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    user_id = request.form.get('user_id')
    user = tenant_query(User).filter_by(id=user_id).first_or_404()
    
    if not _same_company(user):
        flash('You can only delete users from your company.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))
    
    if user.id == current_user.id or user.is_company_admin:
        flash('A Company Admin cannot be removed through team-member deletion.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    try:
        db.session.delete(user)
        db.session.commit()
        logger.info(f"Team member deleted: {user.company_email} by {current_user.company_email} (ID: {current_user.id}, IP: {request.remote_addr})")
        flash('Team member deleted successfully.', 'success')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error deleting team member: {str(e)} (IP: {request.remote_addr})")
        flash('An error occurred while deleting the team member.', 'danger')

    return redirect(url_for('project_dashboard.dashboard'))

@project_dashboard_bp.route('/transfer_company_admin', methods=['POST'])
@login_required
def transfer_company_admin():
    """Transfer tenant administration with approval from the current Company Admin."""
    if not _can_manage_company_team():
        flash('Only the current Company Admin can transfer administration.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    target = tenant_query(User).filter_by(
        id=request.form.get('user_id')
    ).first_or_404()
    if target.id == current_user.id:
        flash('The selected user is already the Company Admin.', 'info')
        return redirect(url_for('project_dashboard.dashboard'))

    company = CompanyRegistry.query.filter_by(
        id=current_user.company_id
    ).with_for_update().first()
    if company is None or company.admin_user_id != current_user.id:
        flash('Company administrator assignment could not be verified.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    try:
        previous_admin_id = current_user.id
        # Subscription fields currently live on the company-admin user record.
        # Move them with the administrator so the company retains its trial/plan state.
        target.trial_started_at = current_user.trial_started_at
        target.trial_ends_at = current_user.trial_ends_at
        target.subscription_plan = current_user.subscription_plan
        target.subscription_status = current_user.subscription_status
        current_user.is_company_admin = False
        target.is_company_admin = True
        company.admin_user_id = target.id
        db.session.add(CompanyAdminAuditEvent(
            company_id=company.id,
            actor_user_id=previous_admin_id,
            previous_admin_user_id=previous_admin_id,
            new_admin_user_id=target.id,
            action='company_admin_transferred',
        ))
        db.session.commit()
        logger.warning(
            "Company Admin transferred (company_id=%s, from_user_id=%s, to_user_id=%s)",
            company.id, current_user.id, target.id
        )
        flash('Company administration was transferred successfully.', 'success')
    except Exception:
        db.session.rollback()
        logger.exception("Company Admin transfer failed (company_id=%s)", current_user.company_id)
        flash('The administrator transfer could not be completed.', 'danger')
    return redirect(url_for('role_workspace.my_workspace'))


@project_dashboard_bp.route('/request_company_deletion', methods=['POST'])
@login_required
def request_company_deletion():
    """Submit a tenant deletion request; never delete tenant data from this route."""
    if not _can_manage_company_team():
        flash('Only the Company Admin can request company deletion.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    if not current_user.company_id:
        flash('The company identity could not be verified.', 'danger')
        return redirect(url_for('project_dashboard.dashboard'))

    company = CompanyRegistry.query.filter_by(
        id=current_user.company_id
    ).with_for_update().first()
    if company is None or company.admin_user_id != current_user.id:
        flash('Only the currently assigned Company Admin can submit this request.', 'danger')
        return redirect(url_for('role_workspace.my_workspace'))

    pending = CompanyDeletionRequest.query.filter_by(
        company_id=current_user.company_id,
        status='pending',
    ).first()
    if pending:
        flash('A company deletion request is already awaiting Platform Super Admin review.', 'info')
        return redirect(url_for('project_dashboard.dashboard'))

    deletion_request = CompanyDeletionRequest(
        company_id=current_user.company_id,
        company_name=current_user.company_name,
        requested_by_user_id=current_user.id,
        reason=(request.form.get('reason') or '').strip()[:2000] or None,
    )
    db.session.add(deletion_request)
    db.session.commit()
    logger.warning(
        "Company deletion requested (company_id=%s, requested_by_user_id=%s, request_id=%s)",
        current_user.company_id, current_user.id, deletion_request.id
    )
    flash('Your request was sent to the Platform Super Admin. No company data has been deleted.', 'success')
    return redirect(url_for('project_dashboard.dashboard'))
