import pytest

from app.core.exceptions import AppException
from app.domain.user.rules import normalize_email, normalize_name, validate_password


@pytest.mark.parametrize("size", [8, 128])
def test_password_limits_accepted(size):
    validate_password("a" * size)


@pytest.mark.parametrize("size", [0, 7, 129])
def test_password_outside_limits_rejected(size):
    with pytest.raises(AppException) as error:
        validate_password("a" * size)
    assert error.value.code == "INVALID_PASSWORD"


def test_name_is_trimmed_and_limited_to_80():
    assert normalize_name("  Ana  ") == "Ana"
    assert normalize_name("a" * 80) == "a" * 80


@pytest.mark.parametrize("name", ["", "   ", "a" * 81])
def test_invalid_name_rejected(name):
    with pytest.raises(AppException) as error:
        normalize_name(name)
    assert error.value.code == "INVALID_NAME"


def test_email_is_normalized():
    assert normalize_email("  Ana@Exemplo.COM ") == "ana@exemplo.com"
