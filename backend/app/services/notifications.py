import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Notification, User

logger = logging.getLogger(__name__)


def create_notification(db: Session, user_id: str, title: str, message: str, kind: str = "info") -> Notification:
    notification = Notification(user_id=user_id, title=title, message=message, kind=kind)
    db.add(notification)
    db.flush()
    return notification


def send_email(user: User, subject: str, body: str) -> bool:
    if not all((settings.smtp_host, settings.smtp_username, settings.smtp_password)):
        logger.info("Email not sent because SMTP is not configured", extra={"recipient": user.email})
        return False
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = user.email
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            client.starttls()
            client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Notification email delivery failed", extra={"recipient": user.email})
        return False
