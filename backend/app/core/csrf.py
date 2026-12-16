"""Proteção CSRF: token por sessão, enviado pelo cliente no header X-CSRF-Token.

O token é o HMAC do token de sessão: muda a cada login, morre com a sessão e não
precisa ser guardado nem de outro segredo. O cookie de sessão é HttpOnly, então o
navegador não calcula o valor sozinho: o front o busca em GET /auth/csrf.
"""
import hashlib
import hmac
from urllib.parse import urlsplit

from fastapi import Request, status

from app.core.config import settings
from app.core.exceptions import AppException

CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def csrf_token_for(session_token: str) -> str:
    return hmac.new(session_token.encode(), b"csrf-token:v1", hashlib.sha256).hexdigest()


def require_csrf(request: Request, session_token: str) -> None:
    if request.method in SAFE_METHODS:
        return
    received = request.headers.get(CSRF_HEADER, "")
    expected = csrf_token_for(session_token)
    if not hmac.compare_digest(received.encode(), expected.encode()):
        raise AppException(
            message="Não foi possível validar a requisição. Atualize a página e tente de novo.",
            code="CSRF_INVALID",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def require_trusted_origin(request: Request) -> None:
    """Para login e cadastro, que acontecem antes de existir sessão (e token).

    Navegadores mandam Origin em POST de outro site. Sem o header (curl, scripts),
    a requisição segue.
    """
    origin = request.headers.get("origin")
    if origin is None or origin in settings.CORS_ORIGINS:
        return
    if urlsplit(origin).netloc == request.headers.get("host"):
        return
    raise AppException(
        message="Origem da requisição não permitida.",
        code="ORIGIN_NOT_ALLOWED",
        status_code=status.HTTP_403_FORBIDDEN,
    )
