"""Security regression tests for tenant registration isolation."""
import pytest
from sqlalchemy.exc import IntegrityError

from extensions import db
from models import AccessLevel, CompanyRegistry, Project, User
from utils import tenant_query, require_same_tenant
from flask_login import login_user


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


def test_temporary_database_reset_endpoint_is_removed(client):
    response = client.get("/_maintenance/reset-database")
    assert response.status_code == 404


def test_tenant_helpers_scope_by_company_id_and_reject_foreign_records(app):
    with app.app_context():
        north = CompanyRegistry(
            company_name="North Star Ltd",
            normalized_name=CompanyRegistry.normalize_name("North Star Ltd"),
        )
        south = CompanyRegistry(
            company_name="South Ridge Ltd",
            normalized_name=CompanyRegistry.normalize_name("South Ridge Ltd"),
        )
        db.session.add_all([north, south])
        db.session.flush()

        owner = User(
            company_name=north.company_name,
            company_email="north-owner@example.com",
            company_phone="+491234567892",
            full_name="North Owner",
            company_address="North Street",
            country="DE",
            access_level=AccessLevel.project_manager,
            totp_confirmed=True,
        )
        own_project = Project(
            project_no="NORTH-1",
            project_name="North Project",
            company_name=north.company_name,
        )
        foreign_project = Project(
            project_no="SOUTH-1",
            project_name="South Project",
            company_name=south.company_name,
        )
        db.session.add_all([owner, own_project, foreign_project])
        db.session.commit()

        assert owner.company_id == north.id
        assert own_project.company_id == north.id
        assert foreign_project.company_id == south.id

        with app.test_request_context():
            login_user(owner)
            assert tenant_query(Project).all() == [own_project]
            with pytest.raises(Exception) as exc_info:
                require_same_tenant(foreign_project)
            assert getattr(exc_info.value, "code", None) == 404


def test_company_id_cannot_be_forged_against_company_name(app):
    with app.app_context():
        north = CompanyRegistry(
            company_name="North Star Ltd",
            normalized_name=CompanyRegistry.normalize_name("North Star Ltd"),
        )
        south = CompanyRegistry(
            company_name="South Ridge Ltd",
            normalized_name=CompanyRegistry.normalize_name("South Ridge Ltd"),
        )
        db.session.add_all([north, south])
        db.session.flush()
        project = Project(
            project_no="FORGED-1",
            project_name="Forged Project",
            company_name=north.company_name,
            company_id=south.id,
        )
        db.session.add(project)
        with pytest.raises(ValueError, match="does not match"):
            db.session.flush()
        db.session.rollback()


def test_authenticated_user_cannot_create_records_for_another_company(app):
    with app.app_context():
        north = CompanyRegistry(
            company_name="North Star Ltd",
            normalized_name=CompanyRegistry.normalize_name("North Star Ltd"),
        )
        south = CompanyRegistry(
            company_name="South Ridge Ltd",
            normalized_name=CompanyRegistry.normalize_name("South Ridge Ltd"),
        )
        db.session.add_all([north, south])
        db.session.flush()
        owner = User(
            company_name=north.company_name,
            company_email="north-writer@example.com",
            company_phone="+491234567893",
            full_name="North Writer",
            company_address="North Street",
            country="DE",
            access_level=AccessLevel.project_manager,
            totp_confirmed=True,
        )
        db.session.add(owner)
        db.session.commit()

        with app.test_request_context():
            login_user(owner)
            db.session.add(Project(
                project_no="CROSS-TENANT-WRITE",
                project_name="Unauthorized South Project",
                company_name=south.company_name,
            ))
            with pytest.raises(ValueError, match="authenticated tenant"):
                db.session.flush()
            db.session.rollback()
