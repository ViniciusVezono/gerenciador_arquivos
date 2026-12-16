from functools import lru_cache

from loguru import logger

from app.core.exceptions import AppException, UnauthorizedException
from app.domain.user import rules
from app.domain.user.entities import User
from app.domain.user.repository import EmailAlreadyUsed, UserRepository
from app.infrastructure.security.password import hash_password, verify_password


@lru_cache
def _dummy_hash() -> str:
    return hash_password("senha-inexistente")


def _registration_failed() -> AppException:
    # Texto neutro: não confirma que o e-mail já tem cadastro
    return AppException(
        message=(
            "Não foi possível criar a conta com esses dados. "
            "Se você já tem cadastro, entre ou redefina sua senha."
        ),
        code="REGISTRATION_FAILED",
    )


def invalid_credentials() -> UnauthorizedException:
    return UnauthorizedException(
        message="E-mail ou senha incorretos.", code="INVALID_CREDENTIALS"
    )


class AuthService:
    def __init__(self, repository: UserRepository):
        self.repository = repository

    def register(
        self, name: str, email: str, password: str, user_id: str | None = None
    ) -> User:
        name = rules.normalize_name(name)
        email = rules.validate_email(email)
        # O hash vem antes da consulta para o tempo de resposta não denunciar o e-mail
        password_hash = hash_password(password)

        if self.repository.get_by_email(email):
            raise _registration_failed()
        try:
            user = self.repository.create(
                User(id=user_id, name=name, email=email, password_hash=password_hash)
            )
        except EmailAlreadyUsed:
            raise _registration_failed()

        logger.info(f"Usuário {user.id} criado.")
        return user

    def authenticate(self, email: str, password: str) -> User:
        if len(password) > rules.PASSWORD_MAX_LENGTH:
            raise invalid_credentials()

        user = self.repository.get_by_email(rules.normalize_email(email))
        # Verifica um hash mesmo sem usuário, para gastar o mesmo tempo
        valid = verify_password(password, user.password_hash if user else _dummy_hash())
        if not user or not valid:
            raise invalid_credentials()
        return user

    def password_unchanged(self, user: User) -> bool:
        return self.repository.get_password_hash(user.id) == user.password_hash

    def get_user(self, user_id: str) -> User | None:
        return self.repository.get_by_id(user_id)
