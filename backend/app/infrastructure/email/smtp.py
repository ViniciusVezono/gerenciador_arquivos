from smtplib import SMTP

from app.core.config import settings


def check_smtp_connection() -> None:
    """Levanta exceção se o servidor SMTP não responder."""
    with SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=2) as client:
        code, _ = client.noop()
        if code != 250:
            raise ConnectionError(f"Resposta SMTP inesperada: {code}")
