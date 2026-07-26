from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote

from .config import settings


class EmailDeliveryError(RuntimeError):
    pass


def verification_url(token: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}/?verify={quote(token, safe='')}"


def send_verification_email(recipient: str, token: str) -> None:
    if not settings.smtp_host:
        raise EmailDeliveryError("Email delivery is not configured")

    link = verification_url(token)
    message = EmailMessage()
    message["Subject"] = "Verify your FileFlow email"
    message["From"] = str(settings.smtp_from_email)
    message["To"] = recipient
    message.set_content(
        "Welcome to FileFlow\n\n"
        "Verify your email address before signing in\n\n"
        f"{link}\n\n"
        f"This link expires in {settings.email_verification_ttl_minutes} minutes\n"
        "If you did not create this account, you can ignore this email\n"
    )

    try:
        if settings.smtp_security == "tls":
            smtp = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
                context=ssl.create_default_context(),
            )
        else:
            smtp = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=settings.smtp_timeout_seconds,
            )
        with smtp:
            if settings.smtp_security == "starttls":
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("Verification email could not be delivered") from exc
