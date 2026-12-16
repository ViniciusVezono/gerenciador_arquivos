from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic_core import PydanticCustomError


def _reject_invalid_characters(value: str) -> str:
    # NUL o Postgres não grava; surrogate solto não existe em UTF-8
    if any(c == "\x00" or "\ud800" <= c <= "\udfff" for c in value):
        raise PydanticCustomError("invalid_characters", "Contém caracteres não permitidos.")
    return value


Text = Annotated[str, AfterValidator(_reject_invalid_characters)]


class RegisterRequest(BaseModel):
    name: Text
    email: Text
    password: Text


class LoginRequest(BaseModel):
    email: Text
    password: Text


class ForgotPasswordRequest(BaseModel):
    email: Text


class ResetPasswordRequest(BaseModel):
    token: Text
    password: Text


class UpdateAccountRequest(BaseModel):
    name: Text


class ChangePasswordRequest(BaseModel):
    current_password: Text
    new_password: Text


class ChangePasswordResponse(BaseModel):
    csrf_token: str | None


class UserResponse(BaseModel):
    """Dados públicos do usuário: o hash da senha nunca sai da API."""

    id: str
    name: str
    email: str

    model_config = ConfigDict(from_attributes=True)
