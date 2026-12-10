"""SMTP email delivery service for password reset security codes."""

from email.message import EmailMessage
import smtplib
import ssl

from backend.config import settings


def is_smtp_configured() -> bool:
    """Return True only when an SMTP host and sender address are configured."""
    return bool(settings.SMTP_HOST.strip() and settings.SMTP_FROM_EMAIL.strip())


def send_password_reset_email(recipient_email: str, username: str, reset_code: str) -> None:
    """Send a single-use password reset security code exclusively to the user's email."""
    if not is_smtp_configured():
        raise RuntimeError(
            "Email delivery (SMTP) is not configured on this server. "
            "Configure SMTP_HOST, SMTP_PORT, SMTP_USERNAME, and SMTP_PASSWORD in .env."
        )

    msg = EmailMessage()
    msg["Subject"] = "knowUR.STARS — Password Reset Security Code"
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello @{username},\n\n"
        f"Your knowUR.STARS password reset security code is:\n\n"
        f"    {reset_code}\n\n"
        "This code expires in 15 minutes and can only be used once.\n"
        "If you did not request a password reset, please ignore this email.\n"
    )

    context = ssl.create_default_context()
    if settings.SMTP_USE_SSL:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=context) as server:
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            if settings.SMTP_USE_TLS:
                server.starttls(context=context)
                server.ehlo()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
