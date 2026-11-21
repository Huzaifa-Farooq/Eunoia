"""Sends email through the SMTP server in .env (SMTP_HOST, SMTP_PORT, SMTP_USERNAME, ...)."""
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings


class EmailNotConfigured(RuntimeError):
    pass


def email_configured() -> bool:
    return bool(settings.SMTP_HOST)


def sender_address() -> str:
    return settings.SMTP_USERNAME


def send_email(msg: EmailMessage) -> None:
    if not email_configured():
        raise EmailNotConfigured("Email is not set up on the server (SMTP_HOST is empty)")
    if "From" not in msg:
        msg["From"] = sender_address()

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as server:
        server.starttls()
        server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(msg)
