from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.domain.user.rules import validate_password

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Valida o tamanho e devolve o hash argon2id (com salt próprio)."""
    validate_password(password)
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False
