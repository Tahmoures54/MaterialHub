"""Tests for the authenticated seven-stage workspace entry point."""
from models import AccessLevel, User
from extensions import db


def _sign_in(client, app):
    with app.app_context():
        user = User(
            company_name="Workspace Test Co",
            company_email="workspace-test@example.com",
            full_name="Workspace Tester",
            company_address="1 Test Road",
            country="US",
            access_level=AccessLevel.project_manager,
        )
        db.session.add(user)
        db.session.commit()
        user_id = str(user.id)
    with client.session_transaction() as session:
        session["_user_id"] = user_id
        session["_fresh"] = True
        session["auth_version"] = 0


def test_workspace_hub_requires_authentication(client):
    response = client.get("/workspace/")
    assert response.status_code in (302, 401)


def test_workspace_hub_shows_seven_stages(client, app):
    _sign_in(client, app)
    response = client.get("/workspace/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for title in (
        "Material Coding System",
        "Engineering Demand",
        "Material Requisition (MR)",
        "Technical Review &amp; Purchase Orders",
        "Delivery",
        "Receiving &amp; Quality Control",
        "Warehouse &amp; Issue",
    ):
        assert title in html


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

def test_legacy_dashboard_url_redirects_to_workspace_hub(client, app):
    _sign_in(client, app)
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/workspace/")



def test_company_admin_sees_company_team_entry(client, app):
    with app.app_context():
        user = User.query.filter_by(company_email="workspace-test@example.com").first()
        user.is_company_admin = True
        db.session.commit()
    response = client.get("/workspace/")
    assert response.status_code == 200
    assert b"Manage team &amp; access" in response.data or b"Manage team & access" in response.data


def test_non_admin_cannot_open_company_team_management(client, app):
    _sign_in(client, app)
    assert client.get("/workspace/team").status_code == 403



def test_authenticated_shell_has_no_legacy_sidebar(client, app):
    _sign_in(client, app)
    response = client.get("/workspace/")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "mh-sidebar" not in html
    assert "mh-menu" not in html


def test_company_admin_can_open_team_management(client, app):
    with app.app_context():
        user = User.query.filter_by(company_email="workspace-test@example.com").first()
        user.is_company_admin = True
        db.session.commit()
    response = client.get("/workspace/team", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/project_dashboard/dashboard")
