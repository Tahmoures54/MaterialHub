"""Stable tenant identity regression tests."""
import pytest
from flask_login import login_user
from sqlalchemy import inspect
from werkzeug.exceptions import NotFound

from extensions import db
from models import CompanyRegistry, Project, User
from models_intelligence import ThreeWayMatch
from utils import company_filter, require_same_tenant, tenant_query
from tests.test_app_integration import _persist_user


def test_company_id_is_populated_from_existing_registry(app):
    user = _persist_user(app, "stable-id@example.com", company="Stable Identity EPC")
    with app.app_context():
        persisted = db.session.get(User, user.id)
        registry = CompanyRegistry.query.filter_by(
            normalized_name="stable identity epc"
        ).one()
        assert persisted.company_id == registry.id


def test_tenant_helpers_authorize_by_company_id_not_display_name(app):
    tenant_a = _persist_user(app, "identity-a@example.com", company="Identity A")
    tenant_b = _persist_user(app, "identity-b@example.com", company="Identity B")

    with app.app_context():
        own = Project(
            project_no="OWN-001",
            project_name="Tenant A project",
            company_name=tenant_a.company_name,
        )
        forged = Project(
            project_no="FORGED-001",
            project_name="Foreign identity with copied display name",
            company_name=tenant_a.company_name,
            company_id=tenant_b.company_id,
        )
        db.session.add_all([own, forged])
        db.session.commit()

        authenticated_user = db.session.get(User, tenant_a.id)
        with app.test_request_context("/"):
            login_user(authenticated_user)
            visible = tenant_query(Project).all()
            assert [row.id for row in visible] == [own.id]
            assert visible[0].company_id == tenant_a.company_id
            with pytest.raises(NotFound):
                require_same_tenant(forged)


def test_company_id_foreign_key_is_present_on_tenant_owned_tables(app):
    expected = {
        "project", "document_sequence", "material_requisition", "material_master",
        "supplier_material", "purchase_order", "quality_control", "delivery",
        "packing_list", "goods_receipt", "osd_report", "warehouse_inventory",
        "warehouse_transaction", "approval", "tender", "bid", "user",
        "report_share", "material_request", "material_trace", "material_document",
        "supplier_score", "rfq", "material_receipt", "supplier_invoice",
        "material_price_history", "schedule_risk", "purchase_order_item",
        "packing_list_line", "goods_receipt_line", "osd_report_line",
        "rfq_supplier", "three_way_match",
    }
    with app.app_context():
        inspector = inspect(db.engine)
        for table in expected:
            assert "company_id" in {column["name"] for column in inspector.get_columns(table)}
            foreign_keys = inspector.get_foreign_keys(table)
            assert any(
                fk["constrained_columns"] == ["company_id"]
                and fk["referred_table"] == "company_registry"
                for fk in foreign_keys
            ), table


def test_company_filter_scopes_child_model_without_company_name(app):
    tenant = _persist_user(app, "child-scope@example.com", company="Child Scope EPC")
    with app.app_context():
        authenticated_user = db.session.get(User, tenant.id)
        with app.test_request_context("/"):
            login_user(authenticated_user)
            scoped = company_filter(ThreeWayMatch.query, ThreeWayMatch)
            sql = str(scoped.statement)
            assert "three_way_match.company_id" in sql


def test_company_id_cannot_be_reassigned_after_persistence(app):
    tenant_a = _persist_user(app, "immutable-a@example.com", company="Immutable A")
    tenant_b = _persist_user(app, "immutable-b@example.com", company="Immutable B")
    with app.app_context():
        project = Project(
            project_no="IMM-001",
            project_name="Tenant-owned project",
            company_name=tenant_a.company_name,
        )
        db.session.add(project)
        db.session.commit()
        project_id = project.id
        original_company_id = project.company_id
        assert original_company_id == tenant_a.company_id

        project.company_id = tenant_b.company_id
        with pytest.raises(ValueError, match="company_id is immutable"):
            db.session.commit()
        db.session.rollback()

        persisted = db.session.get(Project, project_id)
        assert persisted.company_id == original_company_id
