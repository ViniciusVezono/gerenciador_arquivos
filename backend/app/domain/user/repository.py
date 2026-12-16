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

    def get_password_hash(self, id: str) -> str | None:
        """Lê o hash atual no banco, sem cache da sessão do ORM."""
        ...

    def update_name(self, id: str, name: str) -> User | None:
        """Troca o nome. Devolve o usuário atualizado, ou None se ele não existe."""
        ...

    def update_password_hash(
        self, id: str, password_hash: str, expected: str | None = None
    ) -> bool:
        """Troca o hash da senha, numa operação só. Com `expected`, só troca se o hash
        atual ainda for esse. Devolve False se nada foi trocado."""
        ...
