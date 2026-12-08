from fastapi import Depends, Request, Response

from app.core.config import settings
from app.core.exceptions import UnauthorizedException
from app.infrastructure.cache.redis import create_redis_client
from app.infrastructure.cache.session_store import SessionStore

SESSION_COOKIE = "session_id"


def _cookie_options() -> dict:
    return {
        "path": "/",
        "httponly": True,
        "samesite": "lax",
        "secure": settings.SESSION_COOKIE_SECURE,
    }


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE, token, max_age=settings.SESSION_TTL_SECONDS, **_cookie_options()
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, **_cookie_options())


def get_session_store() -> SessionStore:
    return SessionStore(create_redis_client(), settings.SESSION_TTL_SECONDS)


def session_expired() -> UnauthorizedException:
    return UnauthorizedException(
        message="Sua sessão expirou. Entre novamente.", code="SESSION_INVALID"
    )


def get_current_user(
    request: Request,
    response: Response,
    sessions: SessionStore = Depends(get_session_store),
) -> str:
    """Id do usuário da sessão. Renova a validade no Redis e no cookie."""
    token = request.cookies.get(SESSION_COOKIE)
    user_id = sessions.get_user_id(token) if token else None
    if not user_id:
        raise session_expired()
    set_session_cookie(response, token)
    return user_id
