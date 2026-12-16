from contextlib import AbstractContextManager
from typing import Callable

from loguru import logger
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.exceptions import AppException
from app.domain.user.repository import UserRepository
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.password_reset_store import PasswordResetStore
from app.infrastructure.cache.session_store import SessionStore
from app.infrastructure.email.smtp import send_password_reset_email
from app.infrastructure.security.password import hash_password


def _invalid_link() -> AppException:
    return AppException(
        message="Este link não pode mais ser usado. Peça um novo para continuar.",
        code="INVALID_RESET_TOKEN",
    )


def send_reset_link(
    open_repository: Callable[[], AbstractContextManager[UserRepository]],
    tokens: PasswordResetStore,
    email: str,
) -> None:
    """Roda depois da resposta: ela e o tempo dela não dependem de o e-mail existir.

    As falhas são registradas só pelo tipo: a mensagem pode trazer o endereço ou o link.
    """
    try:
        with open_repository() as repository:
            user = repository.get_by_email(email)
        if not user:
            return
        token = tokens.create(user.id)
        link = f"{settings.FRONTEND_URL}/redefinir-senha?token={token}"
        send_password_reset_email(user.email, link)
    except Exception as exc:
        logger.error(f"Falha ao enviar o link de redefinição de senha: {type(exc).__name__}")


def reset_password(
    repository: UserRepository,
    tokens: PasswordResetStore,
    sessions: SessionStore,
    login_limiter: LoginLimiter,
    token: str,
    password: str,
) -> None:
    if not tokens.exists(token):
        raise _invalid_link()
    # Valida e calcula o hash antes de gastar o token: senha recusada não queima o link
    password_hash = hash_password(password)

    # O consumo já encerra as sessões: se o Redis cair aqui, a senha não muda
    user_id = tokens.consume(token)
    if not user_id or not repository.update_password_hash(user_id, password_hash):
        raise _invalid_link()

    # De novo depois do commit: derruba quem entrou com a senha antiga nesse intervalo
    try:
        sessions.end_all(user_id)
    except RedisError:
        logger.error(f"Senha do usuário {user_id} trocada, mas o 2º encerramento de sessões falhou.")
    # Quem errou a senha antiga até bloquear precisa conseguir entrar com a nova.
    # A senha já mudou: uma falha aqui não muda a resposta.
    try:
        user = repository.get_by_id(user_id)
        if user:
            login_limiter.clear_email(user.email)
    except Exception as exc:
        logger.error(f"Limite de login do usuário {user_id} não foi zerado: {type(exc).__name__}")
    logger.info(f"Senha do usuário {user_id} redefinida.")
