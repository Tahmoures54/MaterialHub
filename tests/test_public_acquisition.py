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
    assert "Sitemap: https://" in body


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
