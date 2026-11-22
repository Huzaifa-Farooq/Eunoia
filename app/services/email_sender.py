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
    return settings.SMTP_FROM or settings.SMTP_USERNAME or "eunoia@localhost"


def send_email(msg: EmailMessage) -> None:
    if not email_configured():
        raise EmailNotConfigured("Email is not set up on the server (SMTP_HOST is empty)")
    if "From" not in msg:
        msg["From"] = sender_address()
    if settings.SMTP_SSL:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=ssl.create_default_context(), timeout=30)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30)
    with server:
        if settings.SMTP_STARTTLS and not settings.SMTP_SSL:
            server.starttls(context=ssl.create_default_context())
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD or "")
        server.send_message(msg)
