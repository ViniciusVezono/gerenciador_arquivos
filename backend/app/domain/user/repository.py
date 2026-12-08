from typing import Protocol

from app.domain.user.entities import User


class EmailAlreadyUsed(Exception):
    pass


class UserRepository(Protocol):
    def get_by_id(self, id: str) -> User | None:
        """Busca um usuário pelo id."""
        ...

    def get_by_email(self, email: str) -> User | None:
        """Busca um usuário pelo e-mail já normalizado."""
        ...

    def create(self, user: User) -> User:
        """Salva um usuário novo. Levanta EmailAlreadyUsed se o e-mail existir."""
        ...
