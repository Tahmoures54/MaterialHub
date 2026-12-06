"""Security regression tests for tenant registration isolation."""
import pytest
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import CompanyRegistry, CompanyDeletionRequest, CompanyAdminAuditEvent, User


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

    with client.session_transaction() as session:
        session["captcha_answer"] = "9"
        session["captcha_question"] = "4 + 5"

    response = client.post("/auth/register", data={
        "company_name": "  EXISTING   ENGINEERING LTD ",
        "company_email": "intruder@example.com",
        "company_phone": "+491234567890",
        "full_name": "Unauthorized User",
        "company_address": "Test Street 10",
        "country": "DE",
        "access_level": "project_manager",
        "captcha_answer": "9",
        "accept_terms": "y",
        "submit": "Register",
    })
    assert response.status_code == 200
    with app.app_context():
        assert User.query.filter_by(company_email="intruder@example.com").count() == 0


def test_new_company_registration_claims_registry_atomically(client, app):
    with client.session_transaction() as session:
        session["captcha_answer"] = "9"
        session["captcha_question"] = "4 + 5"

    response = client.post("/auth/register", data={
        "company_name": "Fresh Engineering Ltd",
        "company_email": "owner@example.com",
        "company_phone": "+491234567891",
        "full_name": "Company Owner",
        "company_address": "Test Street 11",
        "country": "DE",
        "access_level": "project_manager",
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


def test_temporary_database_reset_endpoint_is_removed(client):
    response = client.get("/_maintenance/reset-database")
    assert response.status_code == 404
