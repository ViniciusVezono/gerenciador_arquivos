from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from redis.exceptions import RedisError

from app.api.deps import get_auth_service, get_current_user
from app.core.security import (
    SESSION_COOKIE,
    clear_session_cookie,
    get_session_store,
    session_expired,
    set_session_cookie,
)
from app.domain.user.entities import User
from app.domain.user.service import AuthService
from app.infrastructure.cache.session_store import SessionStore
from app.schemas.user import LoginRequest, RegisterRequest, UserResponse

router = APIRouter()


def _start_session(
    request: Request, response: Response, sessions: SessionStore, user: User
) -> User:
    # Nunca reaproveita um token que o navegador já tinha
    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        sessions.delete(previous)
    set_session_cookie(response, sessions.create(user.id))
    return user


def _discard(sessions: SessionStore, token: str | None) -> None:
    """Apaga uma sessão que não será usada; se o Redis falhar, ela expira pelo TTL."""
    if token:
        try:
            sessions.delete(token)
        except RedisError:
            pass


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    data: RegisterRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    sessions: SessionStore = Depends(get_session_store),
):
    # A sessão é gravada antes de olhar o e-mail ou criar a conta: com o Redis fora,
    # a resposta é 503 sem nada criado, igual para e-mail novo ou já cadastrado.
    user_id = str(uuid4())
    token = sessions.create(user_id)
    try:
        user = service.register(data.name, data.email, data.password, user_id=user_id)
    except Exception:
        _discard(sessions, token)
        raise

    _discard(sessions, request.cookies.get(SESSION_COOKIE))
    set_session_cookie(response, token)
    return user


@router.post("/login", response_model=UserResponse)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    sessions: SessionStore = Depends(get_session_store),
):
    user = service.authenticate(data.email, data.password)
    return _start_session(request, response, sessions, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    sessions: SessionStore = Depends(get_session_store),
):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        sessions.delete(token)
    clear_session_cookie(response)


@router.get("/me", response_model=UserResponse)
def me(
    user_id: str = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    user = service.get_user(user_id)
    if not user:
        raise session_expired()
    return user
