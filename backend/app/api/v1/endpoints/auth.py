from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from loguru import logger
from redis.exceptions import RedisError

from app.api.deps import get_auth_service, get_current_user
from app.core.csrf import csrf_token_for, require_csrf, require_trusted_origin
from app.core.exceptions import AppException, UnauthorizedException
from app.core.security import (
    SESSION_COOKIE,
    clear_session_cookie,
    get_login_limiter,
    get_session_store,
    session_expired,
    set_session_cookie,
)
from app.domain.user.entities import User
from app.domain.user.rules import normalize_email
from app.domain.user.service import AuthService
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.session_store import SessionStore
from app.schemas.user import LoginRequest, RegisterRequest, UserResponse

router = APIRouter()


def _too_many_attempts(wait_seconds: int) -> AppException:
    minutes = -(-wait_seconds // 60)
    unit = "minuto" if minutes == 1 else "minutos"
    return AppException(
        message=f"Muitas tentativas de login. Tente de novo em {minutes} {unit}.",
        code="TOO_MANY_ATTEMPTS",
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(wait_seconds)},
    )


def _discard(sessions: SessionStore, token: str | None) -> None:
    """Apaga uma sessão que não será usada; se o Redis falhar, ela expira pelo TTL."""
    if token:
        try:
            sessions.delete(token)
        except RedisError:
            pass


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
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


@router.post(
    "/login", response_model=UserResponse, dependencies=[Depends(require_trusted_origin)]
)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
    sessions: SessionStore = Depends(get_session_store),
    limiter: LoginLimiter = Depends(get_login_limiter),
):
    email = normalize_email(data.email)
    ip = request.client.host if request.client else "desconhecido"
    wait_seconds = limiter.hit(email, ip)
    if wait_seconds:
        raise _too_many_attempts(wait_seconds)

    try:
        user = service.authenticate(data.email, data.password)
    except UnauthorizedException:
        # O acerto grava a sessão; o erro faz uma gravação equivalente. Se o Redis
        # cair, os dois respondem 503 e a resposta não confirma a senha.
        sessions.check_writable()
        raise

    token = sessions.create(user.id)
    # Daqui em diante, falha do Redis não muda a resposta
    try:
        limiter.succeeded(email, ip)
    except RedisError:
        logger.warning("Não foi possível descontar a tentativa de login no Redis.")
    # Nunca reaproveita um token que o navegador já tinha
    _discard(sessions, request.cookies.get(SESSION_COOKIE))
    set_session_cookie(response, token)
    return user


@router.get("/csrf")
def csrf(
    request: Request,
    response: Response,
    user_id: str = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": csrf_token_for(request.cookies[SESSION_COOKIE])}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    sessions: SessionStore = Depends(get_session_store),
):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        # Sem cookie não há o que encerrar. Não manda Set-Cookie: um POST de outro
        # site chega sem o cookie (SameSite=Lax) e não pode apagá-lo.
        return
    require_csrf(request, token)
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
