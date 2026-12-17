"""Outbound email over SMTP. Development and tests use the Mailpit container."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.secret("smtp_password"))
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        # Do not leak delivery failures to callers (account enumeration); alert instead.
        log.exception("email_delivery_failed", extra={"subject": subject})


def invitation_email(to: str, org_name: str, link: str, ttl_hours: int) -> None:
    send_email(
        to,
        f"You're invited to {org_name} on Cognivue",
        f"""You have been invited to join {org_name} on Cognivue.

Activate your account here (valid for {ttl_hours} hours, single use):
{link}

If you were not expecting this invitation you can ignore this email.
""",
    )


def password_reset_email(to: str, link: str, ttl_minutes: int) -> None:
    send_email(
        to,
        "Reset your Cognivue password",
        f"""A password reset was requested for your Cognivue account.

Reset your password here (valid for {ttl_minutes} minutes, single use):
{link}

If you did not request this, you can ignore this email; your password is unchanged.
""",
    )
