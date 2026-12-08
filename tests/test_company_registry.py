"""Security regression tests for tenant registration isolation."""
import pytest
import time

from services.registration_captcha import make_captcha_digest
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import AccessLevel, CompanyRegistry, CompanyDeletionRequest, CompanyAdminAuditEvent, User


def _seed_valid_captcha(client, app, answer="9", issued_at=None):
    nonce = "pytest-registration-nonce"
    with client.session_transaction() as session:
        session["captcha_nonce"] = nonce
        session["captcha_digest"] = make_captcha_digest(app.config["SECRET_KEY"], nonce, answer)
        session["captcha_question"] = "4 + 5"
        session["captcha_issued_at"] = time.time() - 3 if issued_at is None else issued_at


def _valid_registration_payload(email="owner@example.com"):
    return {
        "company_name": "Fresh Engineering Ltd",
        "company_email": email,
        "company_phone": "+491234567891",
        "full_name": "Company Owner",
        "company_address": "Test Street 11",
        "country": "DE",
        "company_type": "company_admin",
        "captcha_answer": "9",
        "accept_terms": "y",
        "submit": "Register",
    }


def test_company_name_normalization_collapses_case_and_whitespace(app):
    with app.app_context():
        assert CompanyRegistry.normalize_name("  North   Star Ltd  ") == "north star ltd"
        assert CompanyRegistry.normalize_name("NORTH STAR LTD") == "north star ltd"


def test_registry_unique_constraint_prevents_duplicate_tenant_claims(app):
    with app.app_context():
        db.session.add(CompanyRegistry(
            company_name="North Star Ltd",
            normalized_name=CompanyRegistry.normalize_name("North Star Ltd"),
        ))
        db.session.commit()

        db.session.add(CompanyRegistry(
            company_name="  NORTH   STAR LTD ",
            normalized_name=CompanyRegistry.normalize_name("  NORTH   STAR LTD "),
        ))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_public_registration_cannot_join_existing_company(client, app):
    with app.app_context():
        db.session.add(CompanyRegistry(
            company_name="Existing Engineering Ltd",
            normalized_name=CompanyRegistry.normalize_name("Existing Engineering Ltd"),
        ))
        db.session.commit()

    _seed_valid_captcha(client, app)

    response = client.post("/auth/register", data={
        "company_name": "  EXISTING   ENGINEERING LTD ",
        "company_email": "intruder@example.com",
        "company_phone": "+491234567890",
        "full_name": "Unauthorized User",
        "company_address": "Test Street 10",
        "country": "DE",
        "company_type": "company_admin",
        "captcha_answer": "9",
        "accept_terms": "y",
        "submit": "Register",
    })
    assert response.status_code == 200
    with app.app_context():
        assert User.query.filter_by(company_email="intruder@example.com").count() == 0


def test_new_company_registration_claims_registry_atomically(client, app):
    _seed_valid_captcha(client, app)

    response = client.post("/auth/register", data={
        "company_name": "Fresh Engineering Ltd",
        "company_email": "owner@example.com",
        "company_phone": "+491234567891",
        "full_name": "Company Owner",
        "company_address": "Test Street 11",
        "country": "DE",
        "company_type": "company_admin",
        "captcha_answer": "9",
        "accept_terms": "y",
        "submit": "Register",
    })
    assert response.status_code == 200
    with app.app_context():
        registry = CompanyRegistry.query.filter_by(
            normalized_name="fresh engineering ltd"
        ).one()
        owner = User.query.filter_by(company_email="owner@example.com").one()
        assert owner.company_name == registry.company_name
        assert owner.company_id == registry.id
        assert owner.is_company_admin is True
        assert owner.is_admin is False
        assert registry.admin_user_id == owner.id
        initial_audit = CompanyAdminAuditEvent.query.filter_by(
            company_id=registry.id,
            action="initial_company_admin_assigned",
        ).one()
        assert initial_audit.new_admin_user_id == owner.id
        deletion_request = CompanyDeletionRequest(
            company_id=registry.id,
            company_name=registry.company_name,
            requested_by_user_id=owner.id,
            reason="Customer requested account closure",
        )
        db.session.add(deletion_request)
        db.session.commit()
        assert deletion_request.status == "pending"
        assert deletion_request.company_id == registry.id



def test_registration_session_never_contains_plaintext_captcha_answer(client):
    response = client.get("/auth/register")
    assert response.status_code == 200
    with client.session_transaction() as session:
        assert "captcha_answer" not in session
        assert session.get("captcha_digest")
        assert session.get("captcha_nonce")
        assert session.get("captcha_issued_at")


def test_registration_rejects_expired_captcha(client, app):
    _seed_valid_captcha(client, app, issued_at=time.time() - 601)
    response = client.post("/auth/register", data=_valid_registration_payload("expired@example.com"))
    assert response.status_code == 200
    with app.app_context():
        assert User.query.filter_by(company_email="expired@example.com").count() == 0


def test_registration_rejects_instant_submission(client, app):
    _seed_valid_captcha(client, app, issued_at=time.time() - 0.1)
    response = client.post("/auth/register", data=_valid_registration_payload("instant@example.com"))
    assert response.status_code == 200
    with app.app_context():
        assert User.query.filter_by(company_email="instant@example.com").count() == 0


def test_registration_honeypot_blocks_automated_submission(client, app):
    _seed_valid_captcha(client, app)
    payload = _valid_registration_payload("bot@example.com")
    payload["website"] = "https://spam.example"
    response = client.post("/auth/register", data=payload)
    assert response.status_code == 200
    with app.app_context():
        assert User.query.filter_by(company_email="bot@example.com").count() == 0


def test_temporary_database_reset_endpoint_is_removed(client):
    response = client.get("/_maintenance/reset-database")
    assert response.status_code == 404


def test_supplier_registration_creates_supplier_tenant_and_supplier_admin(client, app):
    _seed_valid_captcha(client, app)
    payload = _valid_registration_payload("supplier-owner@example.com")
    payload.update({
        "company_name": "North Star Supply Ltd",
        "company_type": "supply_manager",
        "store_name": "North Star Industrial Supply",
    })

    response = client.post("/auth/register", data=payload)
    assert response.status_code == 200

    with app.app_context():
        registry = CompanyRegistry.query.filter_by(
            normalized_name="north star supply ltd"
        ).one()
        supplier = User.query.filter_by(
            company_email="supplier-owner@example.com"
        ).one()
        assert registry.company_type == "supplier"
        assert registry.admin_user_id == supplier.id
        assert supplier.company_id == registry.id
        assert supplier.access_level == AccessLevel.supplier
        assert supplier.is_company_admin is True
        assert supplier.store_name == "North Star Industrial Supply"


def test_registration_form_places_account_type_before_organization_and_admin(client):
    response = client.get("/auth/register")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    account_type = page.index('id="account-type-title"')
    organization = page.index('id="company-section-title"')
    administrator = page.index('id="account-section-title"')
    assert account_type < organization < administrator
    assert "Supplier Display Name" in page
    assert "Create your MaterialHub account" in page
