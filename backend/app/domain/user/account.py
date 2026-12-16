"""Conta do usuário logado: edição do nome e troca de senha."""
from loguru import logger
from redis.exceptions import RedisError

from app.core.exceptions import AppException
from app.core.security import session_expired
from app.domain.user import rules
from app.domain.user.entities import User
from app.domain.user.repository import UserRepository
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.session_store import SessionStore
from app.infrastructure.security.password import hash_password, verify_password


def _wrong_current_password() -> AppException:
    # 400, e não 401: a sessão continua válida e o front não deve ir para o login
    return AppException(message="Senha atual incorreta.", code="INVALID_CURRENT_PASSWORD")


def rename(repository: UserRepository, user_id: str, name: str) -> User:
    user = repository.update_name(user_id, rules.normalize_name(name))
    if not user:
        raise session_expired()
    return user


def change_password(
    repository: UserRepository,
    sessions: SessionStore,
    user: User,
    current_password: str,
    new_password: str,
) -> str | None:
    """Troca a senha e encerra as sessões e os links de redefinição do usuário.

    Devolve o token de uma sessão nova para quem pediu a troca, ou None se a senha
    mudou mas não foi possível abrir a sessão (o usuário entra de novo).
    A contagem de tentativas fica com quem chama.
    """
    if len(current_password) > rules.PASSWORD_MAX_LENGTH or not verify_password(
        current_password, user.password_hash
    ):
        # O acerto grava no Redis; o erro faz uma gravação equivalente. Com o Redis
        # sem gravar, os dois respondem 503 e a resposta não confirma a senha.
        sessions.check_writable()
        raise _wrong_current_password()
    new_hash = hash_password(new_password)

    # Antes de gravar: se o Redis cair aqui, a senha não muda
    sessions.end_all(user.id)
    # Só grava sobre o hash conferido acima: se outra troca ou uma redefinição
    # terminou no meio do caminho, a senha informada já não é a atual
    if not repository.update_password_hash(user.id, new_hash, expected=user.password_hash):
        raise _wrong_current_password()

    logger.info(f"Senha do usuário {user.id} alterada.")
    token = None
    try:
        # De novo depois do commit: derruba quem entrou com a senha antiga nesse
        # intervalo e os links de redefinição criados nele
        sessions.end_all(user.id)
        token = sessions.create(user.id)
        # Uma redefinição pode ter terminado depois do commit acima
        if repository.get_password_hash(user.id) != new_hash:
            sessions.delete(token)
            return None
    except Exception as exc:
        # A senha já mudou: responder erro faria o usuário tentar de novo à toa
        logger.error(
            f"Senha do usuário {user.id} trocada, mas a renovação da sessão falhou: "
            f"{type(exc).__name__}"
        )
        if token:
            try:
                sessions.delete(token)
            except RedisError:
                pass
        return None
    return token
