"""Pengiriman email lewat SMTP. Tanpa SMTP, isi pesan ditulis ke log API."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import settings

log = logging.getLogger("semweb.mail")


def enabled() -> bool:
    return bool(settings.smtp_host)


def send(to: str, subject: str, body: str) -> bool:
    """Kirim email teks. Mengembalikan False bila SMTP belum diatur atau gagal."""
    if not enabled():
        log.warning("SMTP belum diatur; email untuk %s tidak dikirim.\n%s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        if settings.smtp_security == "ssl":
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, context=ctx, timeout=20
            ) as s:
                _login_send(s, msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as s:
                if settings.smtp_security == "starttls":
                    s.starttls(context=ssl.create_default_context())
                _login_send(s, msg)
    except (OSError, smtplib.SMTPException):
        log.exception("Gagal mengirim email ke %s", to)
        return False
    return True


def _login_send(s: smtplib.SMTP, msg: EmailMessage) -> None:
    if settings.smtp_user:
        s.login(settings.smtp_user, settings.smtp_password)
    s.send_message(msg)
