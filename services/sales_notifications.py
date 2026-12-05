"""Low-volume, best-effort Resend notifications for important business events."""

import http.client
import json
import logging
import os
import ssl
from datetime import datetime, timezone

from redis import Redis

logger = logging.getLogger(__name__)
RESEND_API_HOST = "api.resend.com"
REDIS_DAILY_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


def _claim_daily_notification_slot() -> bool:
    """Fail closed unless shared Redis grants one of the small daily alert slots."""
    storage_uri = (os.getenv("RATELIMIT_STORAGE_URI") or "").strip()
    if not storage_uri.startswith(("redis://", "rediss://")):
        logger.warning("Email alert suppressed: shared Redis is not configured.")
        return False

    try:
        daily_limit = int(os.getenv("EMAIL_ALERT_DAILY_LIMIT", "3"))
        if daily_limit < 1:
            return False
        client = Redis.from_url(
            storage_uri,
            socket_connect_timeout=2,
            socket_timeout=2,
            decode_responses=True,
        )
        try:
            day = datetime.now(timezone.utc).strftime("%Y%m%d")
            key = f"materialhub:email-alerts:daily:{day}"
            count = client.eval(REDIS_DAILY_LIMIT_SCRIPT, 1, key, 172800)
            return int(count) <= daily_limit
        finally:
            client.close()
    except Exception as exc:
        logger.warning("Email alert suppressed by daily limiter (%s).", type(exc).__name__)
        return False


def send_sales_inquiry_notification(inquiry) -> bool:
    """Send one idempotent inquiry alert; never raise into the public form handler."""
    api_key = (os.getenv("RESEND_API_KEY") or "").strip()
    sender = (os.getenv("RESEND_FROM_EMAIL") or "").strip()
    recipient = (os.getenv("SALES_NOTIFICATION_TO") or "").strip()
    if not api_key or not sender or not recipient:
        return False

    try:
        if not _claim_daily_notification_slot():
            return False

        inquiry_id = getattr(inquiry, "id", None)
        if inquiry_id is None:
            logger.warning("Email alert skipped: inquiry has no persisted identifier.")
            return False

        payload = {
            "from": sender,
            "to": [recipient],
            "reply_to": inquiry.email,
            "subject": "New MaterialHub demo inquiry",
            "text": (
                "A new demo/contact inquiry was received.\n\n"
                f"Name: {inquiry.name}\n"
                f"Email: {inquiry.email}\n"
                f"Company: {inquiry.company or '-'}\n"
                f"Message: {inquiry.message or '-'}\n"
                f"Inquiry ID: {inquiry_id}\n"
            ),
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Idempotency-Key": f"materialhub-inquiry/{inquiry_id}",
        }
        with http.client.HTTPSConnection(
            RESEND_API_HOST,
            timeout=10,
            context=ssl.create_default_context(),
        ) as connection:
            connection.request(
                "POST",
                "/emails",
                body=json.dumps(payload).encode("utf-8"),
                headers=headers,
            )
            response = connection.getresponse()
            if response.status not in (200, 201):
                logger.warning("Resend rejected inquiry alert (HTTP %s).", response.status)
                return False
            response.read()
        return True
    except Exception as exc:
        logger.warning("Resend inquiry alert failed (%s).", type(exc).__name__)
        return False
