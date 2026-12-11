"""Transactional, tenant-aware domain audit event recording with secret redaction."""
import json
import re

from flask_login import current_user

from extensions import db
from models import DomainAuditEvent

_SENSITIVE_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|cookie|credential|private[_-]?key)",
    re.IGNORECASE,
)
_REDACTED = "[REDACTED]"


def _redact(value, depth=0):
    """Recursively remove credential-like fields before persisting snapshots."""
    if depth > 8:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {
            str(key): (_REDACTED if _SENSITIVE_KEY.search(str(key)) else _redact(item, depth + 1))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item, depth + 1) for item in value[:200]]
    if isinstance(value, str):
        return value[:4000]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:4000]


def _serialize_snapshot(value):
    if value is None:
        return None
    return json.dumps(_redact(value), ensure_ascii=False, sort_keys=True, default=str)


def record_domain_event(*, entity, action, before=None, after=None, tenant=None):
    """Add an immutable audit event to the current transaction.

    The caller commits or rolls back the business mutation and event together.
    Snapshots are centrally scrubbed; never pass secrets intentionally.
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
        before_data=_serialize_snapshot(before),
        after_data=_serialize_snapshot(after),
    )
    db.session.add(event_row)
    return event_row
