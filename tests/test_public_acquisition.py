"""Regression tests for the public acquisition funnel and low-volume Resend alerts."""

import http.client

from models import ContactInquiry, User, AccessLevel, CompanyRegistry, db


class FakeRedis:
    def __init__(self, count=1):
        self.count = count
        self.closed = False

    def eval(self, _script, _numkeys, _key, _ttl):
        return self.count

    def close(self):
        self.closed = True


class FakeResponse:
    status = 200

    def read(self):
        return b'{"id":"email_test_id"}'


class FakeHTTPSConnection:
    def __init__(self, host, timeout, context):
        assert host == "api.resend.com"
        assert timeout == 10
        assert context is not None
        self.request_data = None

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def request(self, method, path, body, headers):
        self.request_data = (method, path, body, headers)
        FakeHTTPSConnection.last_request = self.request_data

    def getresponse(self):
        return FakeResponse()


def configure_resend(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "MaterialHub <alerts@example.test>")
    monkeypatch.setenv("SALES_NOTIFICATION_TO", "sales@example.test")
    monkeypatch.setenv("RATELIMIT_STORAGE_URI", "rediss://redis.example.test:6379")
    monkeypatch.setenv("EMAIL_ALERT_DAILY_LIMIT", "3")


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


def test_homepage_hero_presents_the_material_lifecycle_without_repeating_stage_chips(client):
    response = client.get("/")

    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "From Engineering Requests" in page
    assert "Warehousing &amp; Live Inventory." in page
    assert "real-time online inventory visibility" in page
    assert "One connected platform for material procurement, supply chain, warehouse operations and real-time online inventory visibility." in page
    assert "Give every team one shared, up-to-date view" in page
    assert "Start 45-Day Free Trial" in page
    assert "Explore the Workflow" in page
    assert 'href="#material-lifecycle"' in page
    assert 'class="lp-hero-steps"' not in page


def test_public_pages_share_one_canonical_seven_stage_lifecycle(client):
    pages = {
        "/": (
            "Material Coding System", "Engineering Demand",
            "Material Requisition (MR)", "Technical Review & Purchase Order",
            "Delivery", "Receiving & Quality Control (QC)", "Warehouse & Issue to Site",
        ),
        "/help/help": (
            "Material Coding System", "Engineering Demand",
            "Material Requisition (MR)", "Technical Review & Purchase Order",
            "Delivery", "Receiving & Quality Control (QC)", "Warehouse & Issue to Site",
        ),
        "/help/about": (
            "Material Coding System", "Engineering Demand",
            "Material Requisition (MR)", "Technical Review & Purchase Order",
            "Delivery", "Receiving & Quality Control (QC)", "Warehouse & Issue to Site",
        ),
        "/help/getting-started": (
            "Material Coding System", "Engineering Demand",
            "Material Requisition (MR)", "Technical Review & Purchase Order",
            "Delivery", "Receiving & Quality Control (QC)", "Warehouse & Issue to Site",
        ),
        "/help/user-guide": (
            "Material Coding System", "Engineering Demand",
            "Material Requisition (MR)", "Technical Review & Purchase Order",
            "Delivery", "Receiving & Quality Control (QC)", "Warehouse & Issue to Site",
        ),
        "/help/user-guide/fa": (
            "سیستم کدینگ متریال", "تعریف نیاز توسط مهندسی",
            "درخواست متریال (MR)", "بررسی فنی و سفارش خرید (PO)",
            "حمل و تحویل", "دریافت و کنترل کیفیت (QC)",
            "انبار و تحویل به محل اجرا",
        ),
    }
    for path, stage_names in pages.items():
        response = client.get(path)
        assert response.status_code == 200, path
        page = response.get_data(as_text=True)
        assert 'id="material-lifecycle"' in page, path
        # The lifecycle is now a single interactive motion graphic: seven
        # selectable stops replace the former seven static stage cards.
        assert page.count('class="mh-flow-stop') == 7, path
        for step in range(7):
            assert f'data-step="{step}"' in page, (path, step)
        for stage_name in stage_names:
            assert stage_name in page, (path, stage_name)

    homepage = client.get("/").get_data(as_text=True)
    assert homepage.count('class="mh-flow-stop') == 7
    assert 'data-lifecycle-motion' in homepage
    assert 'class="lp-step"' not in homepage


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


def test_resend_notification_sends_once_with_idempotency_and_daily_cap(monkeypatch):
    from services import sales_notifications

    configure_resend(monkeypatch)
    fake_redis = FakeRedis(count=1)
    monkeypatch.setattr(sales_notifications.Redis, "from_url", lambda *_a, **_k: fake_redis)
    monkeypatch.setattr(
        sales_notifications.http.client,
        "HTTPSConnection",
        FakeHTTPSConnection,
    )
    inquiry = ContactInquiry(
        id=42,
        name="Procurement Lead",
        email="buyer@example.test",
        company="Example EPC",
        message="Please arrange a demo.",
    )

    assert sales_notifications.send_sales_inquiry_notification(inquiry) is True
    method, path, body, headers = FakeHTTPSConnection.last_request
    assert (method, path) == ("POST", "/emails")
    assert headers["Authorization"] == "Bearer re_test_key"
    assert headers["Idempotency-Key"] == "materialhub-inquiry/42"
    assert b"buyer@example.test" in body
    assert fake_redis.closed is True


def test_resend_alert_is_suppressed_after_daily_limit(monkeypatch):
    from services import sales_notifications

    configure_resend(monkeypatch)
    fake_redis = FakeRedis(count=4)
    monkeypatch.setattr(sales_notifications.Redis, "from_url", lambda *_a, **_k: fake_redis)
    monkeypatch.setattr(
        sales_notifications.http.client,
        "HTTPSConnection",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("must not send")),
    )
    inquiry = ContactInquiry(
        id=43,
        name="Another Lead",
        email="another@example.test",
    )

    assert sales_notifications.send_sales_inquiry_notification(inquiry) is False


def test_resend_alert_fails_closed_when_redis_is_unavailable(monkeypatch):
    from services import sales_notifications

    configure_resend(monkeypatch)

    def unavailable(*_args, **_kwargs):
        raise ConnectionError("Redis unavailable")

    monkeypatch.setattr(sales_notifications.Redis, "from_url", unavailable)
    monkeypatch.setattr(
        sales_notifications.http.client,
        "HTTPSConnection",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("must not send")),
    )
    inquiry = ContactInquiry(id=44, name="Lead", email="lead@example.test")

    assert sales_notifications.send_sales_inquiry_notification(inquiry) is False


def test_resend_failure_does_not_break_inquiry_submission(app, client, monkeypatch):
    from services import sales_notifications

    configure_resend(monkeypatch)
    monkeypatch.setattr(
        sales_notifications.Redis,
        "from_url",
        lambda *_a, **_k: FakeRedis(count=1),
    )

    def fail_resend(*_args, **_kwargs):
        raise OSError("Resend unavailable")

    monkeypatch.setattr(
        sales_notifications.http.client,
        "HTTPSConnection",
        fail_resend,
    )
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


def test_resend_is_disabled_without_credentials(monkeypatch):
    from services import sales_notifications

    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("RESEND_FROM_EMAIL", raising=False)
    monkeypatch.delenv("SALES_NOTIFICATION_TO", raising=False)
    inquiry = ContactInquiry(id=45, name="Lead", email="lead@example.test")

    assert sales_notifications.send_sales_inquiry_notification(inquiry) is False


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


def test_homepage_integrates_workflow_preview_without_showing_subscription_prices(client):
    response = client.get("/")

    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'id="sample-workflow"' in page
    assert 'id="pricing"' not in page
    assert "Illustrative project data" in page
    assert "See material status at a glance" in page
    assert "Starter" not in page
    assert "Professional" not in page
    assert 'class="lp-price-card"' not in page
    assert "$19" not in page
    assert "$49" not in page
    assert "$99" not in page
    assert "Every project has a story." in page
    assert "What if every team could see the same material story?" in page
    assert "Suppliers need to be seen." in page
    assert "public Supplier Marketplace" in page
    assert "Illustrative data only" in page
    assert "Outstanding to warehouse means required quantity minus accepted receipts" in page
    assert "420 m = 200 m + 220 m" in page
    assert 'href="/demo"' not in page
    assert 'href="/pricing"' not in page
    assert "Pricing" not in page


def test_demo_compatibility_url_still_redirects_to_homepage_sample(client):
    demo = client.get("/demo", follow_redirects=False)

    assert demo.status_code == 302
    assert demo.headers["Location"].endswith("/#sample-workflow")


def _create_company_user(app, client, is_company_admin):
    with app.app_context():
        company = CompanyRegistry(
            company_name="Pricing Test Company",
            normalized_name="pricing test company",
            company_type="execution_company",
        )
        db.session.add(company)
        db.session.flush()
        user = User(
            company_name="Pricing Test Company",
            company_email=(
                "admin-pricing@example.test" if is_company_admin
                else "member-pricing@example.test"
            ),
            full_name="Pricing Test User",
            company_address="Test Address",
            country="US",
            access_level=AccessLevel.project_manager,
            is_company_admin=is_company_admin,
            trial_started_at=None,
            trial_ends_at=None,
            subscription_plan="trial",
            subscription_status="trial",
        )
        db.session.add(user)
        db.session.flush()
        if is_company_admin:
            company.admin_user_id = user.id
        db.session.commit()
        user_id = user.id

    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
        session["auth_version"] = 0


def test_pricing_page_requires_authenticated_company_administrator(client):
    response = client.get("/pricing", follow_redirects=False)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_company_administrator_can_view_separate_pricing_page(app, client):
    _create_company_user(app, client, is_company_admin=True)

    response = client.get("/pricing")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Choose the right plan for your company" in page
    assert "$19" in page
    assert "$49" in page
    assert "$99" in page
    assert "online checkout and automatic payment processing are not enabled" in page
    assert "Back to Control Center" in page


def test_regular_company_member_cannot_open_pricing_page(app, client):
    _create_company_user(app, client, is_company_admin=False)

    response = client.get("/pricing", follow_redirects=True)
    assert response.status_code == 200
    assert b"Company subscription requires attention" in response.data
    assert b"verified Company Admin" in response.data


def test_only_company_admin_sees_subscription_card_in_control_center(app, client):
    _create_company_user(app, client, is_company_admin=True)
    response = client.get("/control-center")
    assert response.status_code == 200
    assert b"Subscription &amp; Plan" in response.data
    assert b'href="/pricing"' in response.data


def test_regular_member_does_not_see_subscription_management_card(app, client):
    _create_company_user(app, client, is_company_admin=False)
    response = client.get("/control-center")
    assert response.status_code == 200
    assert b"Subscription &amp; Plan" not in response.data
    assert b'href="/pricing"' not in response.data

def test_supplier_marketplace_is_publicly_discoverable(client):
    homepage = client.get("/")
    assert homepage.status_code == 200
    assert b'href="/material_marketplace"' in homepage.data
    assert b"Supplier Marketplace" in homepage.data

    marketplace = client.get("/material_marketplace")
    assert marketplace.status_code == 200
    assert b"MaterialHub Marketplace" in marketplace.data
    assert b"Advanced filters" in marketplace.data

    # GET filters must render safely and remain shareable as a URL.
    filtered = client.get(
        "/material_marketplace?material_type=Steel&supplier=Example&min_price=10"
    )
    assert filtered.status_code == 200
    assert b"MaterialHub Marketplace" in filtered.data

    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    assert b"/material_marketplace" in sitemap.data

