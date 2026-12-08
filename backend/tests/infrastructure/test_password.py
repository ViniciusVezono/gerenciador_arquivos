import pytest

from app.core.exceptions import AppException
from app.infrastructure.security.password import hash_password, verify_password


def test_hash_is_argon2_and_never_contains_the_password():
    password_hash = hash_password("senha-de-teste")

    assert password_hash.startswith("$argon2id$")
    assert "senha-de-teste" not in password_hash
    assert password_hash != hash_password("senha-de-teste")


def test_verify_password():
    password_hash = hash_password("senha-de-teste")

    assert verify_password("senha-de-teste", password_hash) is True
    assert verify_password("outra-senha", password_hash) is False
    assert verify_password("senha-de-teste", "nao-e-um-hash") is False


def test_short_password_is_not_hashed():
    with pytest.raises(AppException):
        hash_password("curta")
