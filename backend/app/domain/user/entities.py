from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    """Usuário do sistema. Guarda apenas o hash da senha, nunca a senha."""

    id: str | None
    name: str
    email: str
    password_hash: str
    created_at: datetime | None = None
