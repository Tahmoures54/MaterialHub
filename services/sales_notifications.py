"""Best-effort email notifications for newly received sales inquiries."""

import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def send_sales_inquiry_notification(inquiry) -> bool:
    """Send an inquiry alert when SMTP is configured; never raise to the caller."""
    host = (os.getenv("SMTP_HOST") or "").strip()
    sender = (os.getenv("MAIL_FROM") or "").strip()
    recipient = (os.getenv("SALES_NOTIFICATION_TO") or "").strip()
    if not host or not sender or not recipient:
        return False

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        timeout = float(os.getenv("SMTP_TIMEOUT", "10"))
        use_tls = (os.getenv("SMTP_USE_TLS", "true").strip().lower()
                   in {"1", "true", "yes", "on"})
        username = os.getenv("SMTP_USERNAME") or ""
        password = os.getenv("SMTP_PASSWORD") or ""

        email = EmailMessage()
        email["Subject"] = f"New MaterialHub demo inquiry from {inquiry.name}"
        email["From"] = sender
        email["To"] = recipient
        email.set_content(
            "A new inquiry was submitted through the MaterialHub website.\n\n"
            f"Name: {inquiry.name}\n"
            f"Email: {inquiry.email}\n"
            f"Company: {inquiry.company or '-'}\n"
            f"Message: {inquiry.message or '-'}\n"
            f"Received: {inquiry.created_at or '-'}\n"
        )

        with smtplib.SMTP(host, port, timeout=timeout) as server:
            if use_tls:
                server.starttls()
            if username:
                server.login(username, password)
            server.send_message(email)
        return True
    except Exception as exc:  # Notification failure must not undo a stored inquiry.
        logger.warning("Sales inquiry email notification failed (%s).", type(exc).__name__)
        return False
