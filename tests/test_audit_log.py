"""Company Admin audit trail authorization and tenant isolation tests."""
from extensions import db
from models import AccessLevel, DomainAuditEvent, User
from tests.test_app_integration import _persist_user, _authenticate_session


def test_company_admin_audit_trail_is_tenant_scoped_and_read_only(client, app):
    company = "Audit Trail EPC"
    admin = _persist_user(app, "audit-admin@example.com", AccessLevel.project_manager, company)
    actor = _persist_user(app, "audit-actor@example.com", AccessLevel.engineering, company)
    other_actor = _persist_user(app, "audit-other@example.com", AccessLevel.engineering, "Other Audit EPC")

    with app.app_context():
        admin_row = db.session.get(User, admin.id)
        admin_row.is_company_admin = True
        db.session.add_all([
            DomainAuditEvent(
                company_id=admin_row.company_id, company_name=company,
                actor_user_id=actor.id, entity_type="material_master", entity_id="101",
                action="material.created", after_data='{"material_code":"MAT-101"}',
            ),
            DomainAuditEvent(
                company_id=other_actor.company_id, company_name="Other Audit EPC",
                actor_user_id=other_actor.id, entity_type="purchase_order", entity_id="202",
                action="purchase_order.created", after_data='{"order_no":"PO-202"}',
            ),
        ])
        db.session.commit()

    _authenticate_session(client, admin)
    response = client.get("/workspace/audit-log")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "material.created" in body
    assert "MAT-101" in body
    assert "purchase_order.created" not in body
    assert "PO-202" not in body
    assert "audit-actor@example.com" not in body


def test_non_company_admin_cannot_read_audit_trail(client, app):
    user = _persist_user(app, "audit-member@example.com", AccessLevel.engineering, "Audit Member EPC")
    _authenticate_session(client, user)
    assert client.get("/workspace/audit-log").status_code == 403


def test_domain_audit_event_rejects_orm_mutation_and_deletion(app):
    with app.app_context():
        event = DomainAuditEvent(company_name="Immutable EPC", entity_type="material", entity_id="1", action="material.created")
        db.session.add(event)
        db.session.commit()
        event.action = "tampered"
        try:
            db.session.commit()
            assert False, "ORM update should be rejected"
        except ValueError:
            db.session.rollback()
        event = db.session.get(DomainAuditEvent, event.id)
        try:
            db.session.delete(event)
            db.session.commit()
            assert False, "ORM delete should be rejected"
        except ValueError:
            db.session.rollback()



def test_audit_snapshot_redacts_secret_fields():
    from services.audit import _serialize_snapshot

    payload = {
        "material_code": "MAT-1",
        "api_token": "must-not-persist",
        "nested": {"password": "also-secret", "description": "visible"},
    }
    serialized = _serialize_snapshot(payload)
    assert "must-not-persist" not in serialized
    assert "also-secret" not in serialized
    assert "[REDACTED]" in serialized
    assert "MAT-1" in serialized


def test_audit_filters_and_pagination_remain_tenant_scoped(client, app):
    from datetime import datetime
    from tests.test_app_integration import _persist_user, _authenticate_session

    admin = _persist_user(app, "audit-filter-admin@example.com", AccessLevel.project_manager, "Audit Filter EPC")
    actor = _persist_user(app, "audit-filter-actor@example.com", AccessLevel.engineering, "Audit Filter EPC")
    foreign_actor = _persist_user(app, "audit-filter-foreign@example.com", AccessLevel.engineering, "Foreign Audit EPC")
    with app.app_context():
        admin_row = db.session.get(User, admin.id)
        admin_row.is_company_admin = True
        for index in range(12):
            db.session.add(DomainAuditEvent(
                company_id=admin_row.company_id,
                company_name=admin_row.company_name,
                actor_user_id=actor.id,
                entity_type="material_master",
                entity_id=str(index + 1),
                action="material.created",
                after_data='{"material_code":"FILTER-MAT"}',
                created_at=datetime(2026, 12, 10, 12, index),
            ))
        db.session.add(DomainAuditEvent(
            company_id=admin_row.company_id,
            company_name=admin_row.company_name,
            actor_user_id=actor.id,
            entity_type="material_requisition",
            entity_id="MR-1",
            action="mr.created",
            created_at=datetime(2026, 12, 11, 12, 0),
        ))
        db.session.add(DomainAuditEvent(
            company_id=foreign_actor.company_id,
            company_name=foreign_actor.company_name,
            actor_user_id=foreign_actor.id,
            entity_type="material_master",
            entity_id="foreign-1",
            action="material.created",
            created_at=datetime(2026, 12, 10, 12, 0),
        ))
        db.session.commit()

    _authenticate_session(client, admin)
    filtered = client.get(
        f"/workspace/audit-log?actor_user_id={actor.id}&action=material.created"
        "&entity_type=material_master&from_date=2026-12-10&to_date=2026-12-10"
    )
    assert filtered.status_code == 200
    filtered_html = filtered.get_data(as_text=True)
    assert "FILTER-MAT" in filtered_html
    assert "mr.created" not in filtered_html
    assert "foreign-1" not in filtered_html

    first_page = client.get("/workspace/audit-log?per_page=10&page=1")
    assert first_page.status_code == 200
    first_html = first_page.get_data(as_text=True)
    assert "Page 1 of 2" in first_html
    assert "Next" in first_html
    second_page = client.get("/workspace/audit-log?per_page=10&page=2")
    assert second_page.status_code == 200
    assert "Page 2 of 2" in second_page.get_data(as_text=True)

    foreign_filter = client.get(f"/workspace/audit-log?actor_user_id={foreign_actor.id}")
    assert foreign_filter.status_code == 200
    assert "foreign-1" not in foreign_filter.get_data(as_text=True)
