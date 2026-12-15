import logging
from email.message import EmailMessage
from smtplib import SMTP, SMTPException
from ssl import create_default_context
from urllib.parse import urlencode

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_password_reset(recipient: str, token: str) -> None:
    query = urlencode({"token": token})
    url = f"{settings.app_url.rstrip('/')}/reset-password?{query}"
    message = EmailMessage()
    message["Subject"] = "Reset your AI Smart Learning Tutor password"
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message.set_content(f"Open this one-time link to reset your password:\n\n{url}\n\n"
                        f"It expires in {settings.password_reset_ttl_minutes} minutes.")
    try:
        with SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            if settings.smtp_starttls:
                server.starttls(context=create_default_context())
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
    except (SMTPException, OSError):
        logger.error("Password reset email delivery failed. Check SMTP configuration.")
