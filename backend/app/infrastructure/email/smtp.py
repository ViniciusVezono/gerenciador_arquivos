from email.message import EmailMessage
from email.utils import parseaddr
from smtplib import SMTP

from app.core.config import settings


def check_smtp_connection() -> None:
    """Levanta exceção se o servidor SMTP não responder."""
    with SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=2) as client:
        code, _ = client.noop()
        if code != 250:
            raise ConnectionError(f"Resposta SMTP inesperada: {code}")


def send_password_reset_email(to: str, link: str) -> None:
    # O smtplib interpreta o destinatário; contas antigas podem ter um endereço
    # gravado que ele leria como outro
    if parseaddr(to)[1] != to:
        raise ValueError("O destinatário interpretado difere do e-mail da conta.")
    message = EmailMessage()
    message["Subject"] = "Redefinição de senha"
    message["From"] = settings.SMTP_FROM
    message["To"] = to
    message.set_content(
        "Recebemos um pedido para redefinir a senha da sua conta.\n\n"
        f"Para criar uma nova senha, abra o link abaixo. Ele vale por 30 minutos "
        "e só pode ser usado uma vez.\n\n"
        f"{link}\n\n"
        "Se você não fez o pedido, ignore este e-mail: sua senha continua a mesma.\n"
    )
    with SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
        client.send_message(message, from_addr=settings.SMTP_FROM, to_addrs=[to])
