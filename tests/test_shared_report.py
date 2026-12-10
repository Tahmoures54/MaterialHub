"""Regression tests for the public shared-report route.

Covers the [MED-1] fix from the tenant-isolation audit (issue #48):
the token IS the authorization credential for `GET /reports/shared/<token>`,
so anonymous and cross-tenant callers with a valid token must receive 200,
while invalid / revoked / expired tokens must fail closed.
"""
import pytest
from datetime import datetime, timedelta, date

import pytz

flask = pytest.importorskip("flask")

from extensions import db
from models import (
    AccessLevel,
    ApprovalStatus,
    CompanyRegistry,
    MaterialMaster,
    MaterialRequisition,
    Project,
    ReportShare,
    User,
)
from tests.test_app_integration import _persist_user, _authenticate_session


def _seed_mr_and_share(app, issuer, *, days=7, revoked=False, expired=False):
    """Create a tenant-owned MaterialRequisition and a ReportShare for it."""
    with app.app_context():
        material = MaterialMaster(
            material_code="SHARED-PIPE",
            family_code="PIP",
            material_name="Shared Pipe",
            description="Shared Pipe",
            unit="EA",
            discipline="Piping",
            fingerprint=("test:" + issuer.company_name + ":SHARED-PIPE").encode().hex().ljust(64, "0")[:64],
            company_name=issuer.company_name,
            company_id=issuer.company_id,
            created_by=issuer.id,
            status="active",
            lifecycle_status="active",
        )
        db.session.add(material)
        db.session.flush()
        project = Project(
            project_no="PRJ-SHARE",
            project_name="Share Project",
            company_name=issuer.company_name,
            company_id=issuer.company_id,
        )
        db.session.add(project)
        db.session.flush()
        mr = MaterialRequisition.from_dict({
            "mr_no": "MR-SHARE-0001",
            "material_id": material.id,
            "item_code": "SHARED-PIPE",
            "material_description": "Shared Pipe",
            "quantity": 5,
            "required_date": date.today() + timedelta(days=14),
            "project_no": "PRJ-SHARE",
            "discipline": "Piping",
        }, issuer.company_name, user_id=issuer.id)
        db.session.add(mr)
        db.session.flush()

        now = datetime.now(pytz.UTC)
        if expired:
            expires_at = now - timedelta(days=1)
        else:
            expires_at = now + timedelta(days=days)
        share = ReportShare(
            token="test-token-share-mr-0001",
            company_name=issuer.company_name,
            company_id=issuer.company_id,
            report_type="MR",
            record_id=mr.id,
            created_by=issuer.id,
            expires_at=expires_at,
            revoked_at=now if revoked else None,
        )
        db.session.add(share)
        db.session.commit()
        return share.token


def test_anonymous_user_can_view_valid_shared_report(client, app):
    """No login required: an anonymous visitor with a valid token gets 200.

    Before the fix this raised AttributeError because tenant_query() assumes
    an authenticated current_user.
    """
    issuer = _persist_user(app, "share-issuer@example.com", AccessLevel.engineering, "Share Issuer Co")
    token = _seed_mr_and_share(app, issuer)

    # Ensure we are NOT authenticated
    client.delete("/auth/logout", follow_redirects=True)
    response = client.get(f"/reports/shared/{token}")
    assert response.status_code == 200, response.data[:400]
    assert b"Shared Pipe" in response.data


def test_cross_tenant_user_can_view_valid_shared_report(client, app):
    """A logged-in user in a different tenant can also view the share.

    The token is the authorization credential, not the viewer's tenant.
    Before the fix the company_name filter returned 404 for cross-tenant
    callers even with a valid token.
    """
    issuer = _persist_user(app, "share-owner@example.com", AccessLevel.engineering, "Owner Co")
    stranger = _persist_user(app, "share-stranger@example.com", AccessLevel.engineering, "Stranger Co")
    token = _seed_mr_and_share(app, issuer)

    _authenticate_session(client, stranger)
    response = client.get(f"/reports/shared/{token}")
    assert response.status_code == 200, response.data[:400]
    assert b"Shared Pipe" in response.data


def test_invalid_token_returns_404(client, app):
    """An unguessable invalid token must fail closed with 404."""
    issuer = _persist_user(app, "bad-token-issuer@example.com", AccessLevel.engineering, "Bad Token Co")
    _seed_mr_and_share(app, issuer)

    response = client.get("/reports/shared/not-a-real-token")
    assert response.status_code == 404


def test_revoked_share_returns_410(client, app):
    """A revoked share must return 410 Gone."""
    issuer = _persist_user(app, "revoked-issuer@example.com", AccessLevel.engineering, "Revoked Co")
    token = _seed_mr_and_share(app, issuer, revoked=True)

    response = client.get(f"/reports/shared/{token}")
    assert response.status_code == 410


def test_expired_share_returns_410(client, app):
    """An expired share must return 410 Gone."""
    issuer = _persist_user(app, "expired-issuer@example.com", AccessLevel.engineering, "Expired Co")
    token = _seed_mr_and_share(app, issuer, expired=True)

    response = client.get(f"/reports/shared/{token}")
    assert response.status_code == 410


def test_revoke_endpoint_still_tenant_scoped(client, app):
    """Only the issuing tenant can revoke a share; cross-tenant users get 404."""
    issuer = _persist_user(app, "revoke-owner@example.com", AccessLevel.engineering, "Revoke Owner Co")
    stranger = _persist_user(app, "revoke-stranger@example.com", AccessLevel.engineering, "Revoke Stranger Co")
    token = _seed_mr_and_share(app, issuer)

    _authenticate_session(client, stranger)
    response = client.post(f"/reports/shared/{token}/revoke")
    assert response.status_code == 404
