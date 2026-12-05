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


def test_contact_request_is_persisted_for_sales_follow_up(app, client, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "blueprints.growth.send_sales_inquiry_notification",
        lambda inquiry: calls.append(inquiry.email),
    )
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
    assert calls == ["release-test@example.com"]


def test_sales_email_notification_is_optional_and_sends(monkeypatch):
    from services import sales_notifications

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("MAIL_FROM", "notices@example.test")
    monkeypatch.setenv("SALES_NOTIFICATION_TO", "sales@example.test")
    monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-password")
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("smtp.example.test", 587, 10.0)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, username, password):
            sent["login"] = (username, password)

        def send_message(self, message):
            sent["message"] = message

    monkeypatch.setattr(sales_notifications.smtplib, "SMTP", FakeSMTP)
    inquiry = ContactInquiry(
        name="Procurement Lead",
        email="buyer@example.test",
        company="Example EPC",
        message="Please arrange a demo.",
    )

    assert sales_notifications.send_sales_inquiry_notification(inquiry) is True
    assert sent["tls"] is True
    assert sent["login"] == ("smtp-user", "smtp-password")
    assert sent["message"]["To"] == "sales@example.test"
    assert "buyer@example.test" in sent["message"].get_content()


def test_contact_is_not_broken_when_sales_email_fails(app, client, monkeypatch):
    from services import sales_notifications

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("MAIL_FROM", "notices@example.test")
    monkeypatch.setenv("SALES_NOTIFICATION_TO", "sales@example.test")

    def fail_smtp(*_args, **_kwargs):
        raise OSError("SMTP unavailable")

    monkeypatch.setattr(sales_notifications.smtplib, "SMTP", fail_smtp)
    response = client.post(
        "/contact",
        data={
            "name": "Durable Inquiry",
            "email": "durable@example.test",
            "company": "Example EPC",
            "message": "Persist even if email is down.",
        },
        follow_redirects=False,
    )

    assert response.status_code == 302
    with app.app_context():
        assert ContactInquiry.query.filter_by(
            email="durable@example.test"
        ).one()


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
