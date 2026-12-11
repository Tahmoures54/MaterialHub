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
