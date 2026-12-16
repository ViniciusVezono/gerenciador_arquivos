import re

from app.core.exceptions import AppException

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
NAME_MAX_LENGTH = 80
EMAIL_MAX_LENGTH = 254
# Fora os caracteres de sintaxe de endereço: com eles o SMTP lê `a<x@y.z>` e
# `(1)x@y.z` como x@y.z e entrega em outra caixa
_EMAIL_CHAR = r'[^@\s<>()\[\],;:"\\]'
_EMAIL_FORMAT = re.compile(rf"{_EMAIL_CHAR}+@{_EMAIL_CHAR}+\.{_EMAIL_CHAR}+")


def validate_password(password: str) -> None:
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise AppException(
            message=(
                f"A senha deve ter de {PASSWORD_MIN_LENGTH} "
                f"a {PASSWORD_MAX_LENGTH} caracteres."
            ),
            code="INVALID_PASSWORD",
        )


def normalize_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise AppException(message="Informe seu nome.", code="INVALID_NAME")
    if len(name) > NAME_MAX_LENGTH:
        raise AppException(
            message=f"O nome deve ter no máximo {NAME_MAX_LENGTH} caracteres.",
            code="INVALID_NAME",
        )
    return name


def normalize_email(email: str) -> str:
    """O e-mail é único sem diferenciar maiúsculas: salve sempre este formato."""
    return email.strip().lower()


def validate_email(email: str) -> str:
    """Devolve o e-mail normalizado ou recusa o formato."""
    email = normalize_email(email)
    if len(email) > EMAIL_MAX_LENGTH or not _EMAIL_FORMAT.fullmatch(email):
        raise AppException(message="Informe um e-mail válido.", code="INVALID_EMAIL")
    return email
