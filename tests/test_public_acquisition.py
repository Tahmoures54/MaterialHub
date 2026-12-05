"""Regression tests for the public acquisition funnel and crawl metadata."""

from models import ContactInquiry


def test_robots_txt_uses_real_line_breaks(client):
    response = client.get("/robots.txt")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "\\n" not in body
    assert body.splitlines()[:5] == [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin",
        "Disallow: /control-center",
        "Disallow: /api/",
    ]
    assert "Sitemap: http://" in body


def test_public_landing_page_does_not_request_missing_logo(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"MaterialHub" in response.data
    assert b"/static/logo.png" not in response.data


def test_contact_request_is_persisted_for_sales_follow_up(app, client):
    response = client.post(
        "/contact",
        data={
            "name": "Release Test",
            "email": "release-test@example.com",
            "company": "Example EPC",
            "message": "Please arrange a material-control demo.",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        inquiry = ContactInquiry.query.filter_by(
            email="release-test@example.com"
        ).one()
        assert inquiry.company == "Example EPC"
        assert inquiry.source == "website"


def test_sales_inquiry_inbox_is_admin_only(app, client):
    from extensions import db
    from models import AccessLevel, ContactInquiry, User

    with app.app_context():
        admin_user = User(
            company_name="MaterialHub",
            company_email="platform-admin@example.com",
            full_name="Platform Admin",
            company_address="Remote",
            country="US",
            access_level=AccessLevel.project_manager,
            is_admin=True,
        )
        regular_user = User(
            company_name="Example EPC",
            company_email="project-user@example.com",
            full_name="Project User",
            company_address="Remote",
            country="US",
            access_level=AccessLevel.project_manager,
            is_admin=False,
        )
        db.session.add_all([admin_user, regular_user])
        db.session.flush()
        admin_id = admin_user.id
        regular_id = regular_user.id
        db.session.add(
            ContactInquiry(
                name="Procurement Lead",
                email="buyer@example.com",
                company="Example EPC",
                message="We need an EPC materials demo.",
                source="website",
            )
        )
        db.session.commit()

    with client.session_transaction() as session:
        session["_user_id"] = str(admin_id)
        session["_fresh"] = True
        session["auth_version"] = 0

    response = client.get("/admin/inquiries")
    assert response.status_code == 200
    assert b"buyer@example.com" in response.data
    assert b"Procurement Lead" in response.data

    with client.session_transaction() as session:
        session["_user_id"] = str(regular_id)
        session["_fresh"] = True
        session["auth_version"] = 0

    denied = client.get("/admin/inquiries")
    assert denied.status_code == 302
    assert "/control-center" in denied.headers["Location"] or "/workspace" in denied.headers["Location"]
