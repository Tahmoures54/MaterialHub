"""Tests for the role-focused workspace and Company Admin onboarding."""
from models import AccessLevel, User, CompanyRegistry
from extensions import db


def _sign_in(client, app, *, company_admin=False):
    with app.app_context():
        registry = None
        if company_admin:
            registry = CompanyRegistry(
                company_name="Workspace Test Co",
                normalized_name="workspace test co",
                company_type="execution_company",
            )
            db.session.add(registry)
            db.session.flush()
        user = User(
            company_name="Workspace Test Co",
            company_id=registry.id if registry else None,
            company_email="workspace-admin@example.com" if company_admin else "workspace-test@example.com",
            full_name="Workspace Tester",
            company_address="1 Test Road",
            country="US",
            access_level=AccessLevel.project_manager,
            is_company_admin=company_admin,
        )
        db.session.add(user)
        db.session.flush()
        if registry:
            registry.admin_user_id = user.id
        db.session.commit()
        user_id = str(user.id)
    with client.session_transaction() as session:
        session["_user_id"] = user_id
        session["_fresh"] = True
        session["auth_version"] = 0
    return user_id


def test_workspace_hub_requires_authentication(client):
    response = client.get("/workspace/")
    assert response.status_code in (302, 401)


def test_workspace_hub_is_a_seven_stage_command_center(client, app):
    _sign_in(client, app)
    response = client.get("/workspace/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Welcome, Workspace Tester" in html
    assert "My pending actions" in html
    for stage_title in [
        "Material Coding System", "Engineering Demand", "Material Requisition (MR)",
        "Technical Review &amp; Purchase Orders", "Delivery", "Receiving &amp; Quality Control",
        "Warehouse &amp; Issue",
    ]:
        assert stage_title in html
    for slug in [
        "material-coding", "engineering-demand", "material-requisition",
        "technical-review-po", "delivery", "receiving-qc", "warehouse-issue",
    ]:
        assert f"/workspace/stages/{slug}" in html
    assert "One material journey. Seven connected stages." in html
    assert "My pending actions" in html
    assert "mh-sidebar" not in html


def test_each_stage_has_an_independent_dashboard(client, app):
    _sign_in(client, app)
    slugs = (
        "material-coding",
        "engineering-demand",
        "material-requisition",
        "technical-review-po",
        "delivery",
        "receiving-qc",
        "warehouse-issue",
    )
    for slug in slugs:
        response = client.get(f"/workspace/stages/{slug}")
        assert response.status_code == 200, slug
    assert client.get("/workspace/stages/not-a-stage").status_code == 404


def test_company_admin_sees_team_management_and_can_open_it(client, app):
    _sign_in(client, app, company_admin=True)
    hub = client.get("/workspace/")
    assert hub.status_code == 200
    assert "Add team members" in hub.get_data(as_text=True)
    response = client.get("/project_dashboard/team")
    assert response.status_code == 200
    assert "Company Team & Administration" in response.get_data(as_text=True)


def test_non_admin_cannot_open_company_team_tools(client, app):
    _sign_in(client, app)
    response = client.get("/project_dashboard/team")
    assert response.status_code == 403
    hub = client.get("/workspace/")
    assert "Add team members" not in hub.get_data(as_text=True)


def test_legacy_dashboard_urls_do_not_render_the_old_dashboard(client, app):
    _sign_in(client, app)
    for path in ("/dashboard", "/project_dashboard/dashboard", "/workspace/engineering"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/workspace/")


def test_company_admin_legacy_dashboard_redirects_to_team_page(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.get("/project_dashboard/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/project_dashboard/team")


def test_company_admin_can_add_a_tenant_scoped_team_member(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.post(
        "/project_dashboard/team",
        data={
            "new_full_name": "Engineering Colleague",
            "new_email": "engineer-added@example.com",
            "new_phone": "",
            "new_access_level": "engineering",
            "add_user": "1",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("Cache-Control") == "no-store"
    with app.app_context():
        member = User.query.filter_by(company_email="engineer-added@example.com").one()
        company = CompanyRegistry.query.filter_by(normalized_name="workspace test co").one()
        assert member.company_id == company.id
        assert member.is_company_admin is False
        assert member.is_admin is False
        assert member.totp_confirmed is True
        assert member.access_level == AccessLevel.engineering


def test_workspace_shows_signed_in_user_and_company_identity(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.get("/workspace/")
    html = response.get_data(as_text=True)
    assert "Welcome, Workspace Tester" in html
    assert "Workspace Test Co" in html
    assert "Company Admin" in html


def test_company_admin_gets_team_setup_prompt_until_a_colleague_is_added(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.get("/workspace/")
    html = response.get_data(as_text=True)
    assert "Bring your operations team into one workspace" in html
    assert "Invite Engineering, Purchasing, Logistics, Quality and Warehouse colleagues" in html
    assert "Add team members" in html
    assert "GET YOUR TEAM READY" in html


def test_company_admin_gets_social_sharing_prompt_after_team_is_added(client, app):
    _sign_in(client, app, company_admin=True)
    added = client.post(
        "/project_dashboard/team",
        data={
            "new_full_name": "Engineering Colleague",
            "new_email": "share-colleague@example.com",
            "new_phone": "",
            "new_access_level": "engineering",
            "add_user": "1",
        },
    )
    assert added.status_code == 200
    response = client.get("/workspace/")
    html = response.get_data(as_text=True)
    assert "THE CANONICAL MATERIAL FLOW" in html
    assert "Team" in html
    assert "2" in html
    assert "Material Coding System" in html
    assert "WhatsApp" not in html
    assert "LinkedIn" not in html


def test_procurement_and_warehouse_roles_get_distinct_tenant_scoped_queues(client, app):
    from tests.test_app_integration import _persist_user, _authenticate_session

    procurement = _persist_user(app, "queue-procurement@example.com", AccessLevel.purchase, "Queue EPC A")
    warehouse = _persist_user(app, "queue-warehouse@example.com", AccessLevel.warehouse, "Queue EPC A")
    _persist_user(app, "queue-other@example.com", AccessLevel.purchase, "Queue EPC B")

    _authenticate_session(client, procurement)
    procurement_html = client.get("/workspace/").get_data(as_text=True)
    assert "Open tenders" in procurement_html
    assert "Purchase orders awaiting release" in procurement_html
    assert "Inventory available for issue" not in procurement_html
    assert "Goods receipt lines awaiting QC" not in procurement_html

    _authenticate_session(client, warehouse)
    warehouse_html = client.get("/workspace/").get_data(as_text=True)
    assert "Inventory available for issue" in warehouse_html
    assert "Goods receipt lines awaiting QC" in warehouse_html
    assert "Open tenders" not in warehouse_html
    assert "Purchase orders awaiting release" not in warehouse_html


def test_quality_role_sees_receiving_qc_queue_but_not_stock_issue_queue(client, app):
    from tests.test_app_integration import _persist_user, _authenticate_session

    quality_user = _persist_user(app, "queue-quality@example.com", AccessLevel.quality, "Queue Quality EPC")
    _authenticate_session(client, quality_user)
    html = client.get("/workspace/").get_data(as_text=True)
    assert "Goods receipt lines awaiting QC" in html
    assert "Inventory available for issue" not in html
    assert "Open tenders" not in html


def test_workspace_header_shows_plan_and_role_for_signed_in_user(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.get("/workspace/")
    html = response.get_data(as_text=True)
    assert "Workspace Tester" in html
    assert "Workspace Test Co" in html
    assert "Company Admin" in html
    assert "45-Day Free Trial" in html
    assert "Trial" in html


def test_all_seven_stage_entry_points_are_visible_to_operational_roles(client, app):
    _sign_in(client, app)
    html = client.get("/workspace/").get_data(as_text=True)
    for slug in (
        "material-coding", "engineering-demand", "material-requisition",
        "technical-review-po", "delivery", "receiving-qc", "warehouse-issue",
    ):
        assert f"/workspace/stages/{slug}" in html


def test_workspace_keeps_team_management_as_a_secondary_admin_action(client, app):
    _sign_in(client, app, company_admin=True)
    html = client.get("/workspace/").get_data(as_text=True)
    assert "Add team members" in html
    assert "THE CANONICAL MATERIAL FLOW" in html
    assert html.index("THE CANONICAL MATERIAL FLOW") < html.index("Add team members")


def test_stage_actions_are_scoped_to_the_assigned_operational_role(client, app):
    from tests.test_app_integration import _persist_user, _authenticate_session

    engineer = _persist_user(app, "stage-engineer@example.com", AccessLevel.engineering, "Stage Role EPC")
    warehouse = _persist_user(app, "stage-warehouse@example.com", AccessLevel.warehouse, "Stage Role EPC")

    _authenticate_session(client, engineer)
    engineering_stage = client.get("/workspace/stages/engineering-demand").get_data(as_text=True)
    warehouse_stage = client.get("/workspace/stages/warehouse-issue").get_data(as_text=True)
    assert "Open Material Requisitions" in engineering_stage
    assert "Warehouse Operations" not in warehouse_stage
    assert "Process visibility" in warehouse_stage

    _authenticate_session(client, warehouse)
    warehouse_stage = client.get("/workspace/stages/warehouse-issue").get_data(as_text=True)
    engineering_stage = client.get("/workspace/stages/engineering-demand").get_data(as_text=True)
    assert "Warehouse Operations" in warehouse_stage
    assert "Process visibility" in engineering_stage
    assert "Open Material Requisitions" not in engineering_stage



def test_company_team_page_is_a_motion_ready_management_center_without_closure_controls(client, app):
    _sign_in(client, app, company_admin=True)
    response = client.get("/project_dashboard/team")
    assert response.status_code == 200
    html = response.get_data(as_text=True)

    assert "Build your operations team." in html
    assert "Team directory" in html
    assert "Search name, email or role" in html
    assert "Create team account" in html
    assert "Company Admin" in html
    assert "Transfer Company Admin" in html
    assert "prefers-reduced-motion" in html
    assert "request_company_deletion" not in html
    assert "Request company closure" not in html
    assert "company-deletion-reason" not in html


def test_company_team_page_keeps_role_update_and_member_removal_controls(client, app):
    _sign_in(client, app, company_admin=True)
    added = client.post(
        "/project_dashboard/team",
        data={
            "new_full_name": "Team Directory Engineer",
            "new_email": "directory-engineer@example.com",
            "new_phone": "",
            "new_access_level": "engineering",
            "add_user": "1",
        },
    )
    assert added.status_code == 200
    html = client.get("/project_dashboard/team").get_data(as_text=True)

    assert "directory-engineer@example.com" in html
    assert 'action="/project_dashboard/update_role"' in html
    assert 'action="/project_dashboard/delete_user"' in html
    assert "Engineering" in html
