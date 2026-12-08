from pydantic import BaseModel, ConfigDict


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    """Dados públicos do usuário: o hash da senha nunca sai da API."""

    id: str
    name: str
    email: str

    model_config = ConfigDict(from_attributes=True)
