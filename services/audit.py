"""Transactional, tenant-aware domain audit event recording."""
import json

from flask_login import current_user

from extensions import db
from models import DomainAuditEvent


def record_domain_event(*, entity, action, before=None, after=None, tenant=None):
    """Add an immutable audit event to the current transaction.

    The caller commits or rolls back the business mutation and event together.
    Only explicitly supplied, non-secret snapshots are persisted.
    """
    owner = tenant or entity
    actor = current_user if getattr(current_user, "is_authenticated", False) else None
    company_name = getattr(owner, "company_name", None) or getattr(actor, "company_name", None)
    if not company_name:
        raise ValueError("A tenant company name is required for domain audit events.")
    company_id = getattr(owner, "company_id", None) or getattr(actor, "company_id", None)
    event_row = DomainAuditEvent(
        company_id=company_id,
        company_name=company_name,
        actor_user_id=getattr(actor, "id", None),
        entity_type=getattr(entity, "__tablename__", entity.__class__.__name__.lower()),
        entity_id=str(getattr(entity, "id", "")),
        action=action,
        before_data=json.dumps(before, ensure_ascii=False, sort_keys=True, default=str) if before is not None else None,
        after_data=json.dumps(after, ensure_ascii=False, sort_keys=True, default=str) if after is not None else None,
    )
    db.session.add(event_row)
    return event_row
