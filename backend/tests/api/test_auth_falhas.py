"""Regressões: log de erro de banco, 422, caracteres inválidos e Redis fora."""
import json

import pytest
from loguru import logger
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.security import SESSION_COOKIE
from app.infrastructure.persistence.database import engine as app_engine
from app.infrastructure.persistence.repositories.user import SQLAlchemyUserRepository
from app.models import User
from tests.api.test_auth import ACCOUNT, LOGIN, api, redis, register  # noqa: F401


@pytest.fixture
def logs():
    lines = []
    sink = logger.add(lines.append, diagnose=False, backtrace=True)
    yield lines
    logger.remove(sink)


def post(api, path, payload):
    # json.dumps escapa NUL e surrogates, como um cliente faria
    return api.post(
        path, content=json.dumps(payload), headers={"Content-Type": "application/json"}
    )


# 1. Erro de banco sem e-mail nem hash no log


def test_app_engine_hides_query_parameters():
    assert app_engine.hide_parameters is True


@pytest.mark.parametrize("error_class", [OperationalError, IntegrityError])
def test_database_error_log_has_no_email_or_hash(api, logs, monkeypatch, error_class):
    secret_hash = "$argon2id$v=19$hash-ficticio"

    def fail(self, email):
        cause = Exception(f"DETAIL: Failing row contains ({email}, {secret_hash}).")
        try:
            raise cause
        except Exception as orig:
            raise error_class(
                "INSERT INTO users",
                {"email": email, "password_hash": secret_hash},
                orig,
            ) from orig

    monkeypatch.setattr(SQLAlchemyUserRepository, "get_by_email", fail)

    response = api.post("/auth/login", json=LOGIN)

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_SERVER_ERROR"
    output = "".join(logs)
    assert error_class.__name__ in output
    assert "test_auth_falhas.py" in output  # os frames continuam no log
    assert LOGIN["email"] not in output
    assert secret_hash not in output
    assert "argon2id" not in output
    assert "Failing row" not in output


def test_hide_parameters_keeps_values_out_of_the_exception():
    engine = create_engine("sqlite://", hide_parameters=app_engine.hide_parameters)
    with engine.connect() as connection, pytest.raises(OperationalError) as error:
        connection.exec_driver_sql("SELECT * FROM nao_existe WHERE x = ?", ("valor-privado",))
    assert "valor-privado" not in str(error.value)


# 2. 422 em pt-BR e sem o que foi enviado

PASSWORD = "senha-que-nao-pode-voltar"


@pytest.mark.parametrize(
    "path,payload,field,message",
    [
        ("/auth/register", {"email": "a@b.co", "password": PASSWORD}, "name", "Campo obrigatório."),
        ("/auth/login", {"password": PASSWORD}, "email", "Campo obrigatório."),
        ("/auth/login", {"email": "a@b.co", "password": [PASSWORD]}, "password", "Deve ser um texto."),
        ("/auth/login", [PASSWORD], "corpo", "O corpo da requisição deve ser um objeto JSON."),
        ("/auth/login", {"email": "a@b.co", "password": PASSWORD + "\x00"}, "password", "Contém caracteres não permitidos."),
        ("/auth/login", {"email": "a@b.co", "password": PASSWORD + "\ud800"}, "password", "Contém caracteres não permitidos."),
    ],
)
def test_422_is_portuguese_and_does_not_echo_input(api, path, payload, field, message):
    response = post(api, path, payload)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert {"campo": field, "mensagem": message} in body["errors"]
    assert message in body["detail"]
    assert set(body) == {"detail", "code", "errors"}
    assert PASSWORD not in response.text


def test_malformed_json_does_not_echo_the_password(api):
    response = api.post(
        "/auth/login",
        content='{"password": "%s",' % PASSWORD,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "O corpo da requisição não é um JSON válido."
    assert PASSWORD not in response.text


# 3. NUL e surrogate


@pytest.mark.parametrize("bad", ["\x00", "\ud800", "\udfff"], ids=["nul", "surrogate-alto", "surrogate-baixo"])
@pytest.mark.parametrize(
    "path,field",
    [
        ("/auth/register", "name"),
        ("/auth/register", "email"),
        ("/auth/register", "password"),
        ("/auth/login", "email"),
        ("/auth/login", "password"),
    ],
)
def test_invalid_characters_are_422_and_touch_nothing(api, db, redis, path, field, bad):
    base = ACCOUNT if path.endswith("register") else LOGIN
    response = post(api, path, {**base, field: f"a{bad}b@exemplo.test"})

    assert response.status_code == 422
    assert response.json()["detail"] == f"{field}: Contém caracteres não permitidos."
    assert db.query(User).count() == 0
    assert redis.data == {}


def test_accents_and_emoji_are_still_accepted(api):
    response = register(api, name="João 🚀")

    assert response.status_code == 201
    assert response.json()["name"] == "João 🚀"


# 4. Redis fora


def break_redis(redis, monkeypatch, error=RedisConnectionError, methods=("set", "getex", "delete")):
    def fail(*args, **kwargs):
        raise error("fora do ar")

    for method in methods:
        monkeypatch.setattr(redis, method, fail)


@pytest.mark.parametrize("error", [RedisConnectionError, RedisTimeoutError])
def test_register_with_redis_down_creates_nothing(api, db, redis, monkeypatch, error):
    with monkeypatch.context() as patch:
        break_redis(redis, patch, error)
        response = register(api)

        assert response.status_code == 503
        assert response.json() == {
            "detail": "Serviço indisponível no momento. Tente de novo em instantes.",
            "code": "SERVICE_UNAVAILABLE",
        }
        assert "set-cookie" not in response.headers
        assert db.query(User).count() == 0

    # Redis de volta: o mesmo cadastro funciona
    assert register(api).status_code == 201
    assert api.get("/auth/me").status_code == 200


def test_register_with_redis_down_does_not_reveal_whether_the_email_exists(
    api, redis, monkeypatch
):
    assert register(api).status_code == 201
    api.cookies.clear()
    break_redis(redis, monkeypatch)

    existing = register(api)
    new = register(api, email="outra@exemplo.com")

    assert (existing.status_code, existing.json()) == (new.status_code, new.json())
    assert existing.status_code == 503


def test_register_succeeds_if_only_the_old_session_cleanup_fails(api, redis, monkeypatch):
    api.cookies.set(SESSION_COOKIE, "token-antigo")
    break_redis(redis, monkeypatch, methods=("delete",))

    assert register(api).status_code == 201


def test_duplicate_stays_neutral_if_redis_drops_after_the_session_write(
    api, redis, monkeypatch
):
    assert register(api).status_code == 201
    api.cookies.clear()
    break_redis(redis, monkeypatch, methods=("delete",))

    response = register(api)

    assert response.status_code == 400
    assert response.json()["code"] == "REGISTRATION_FAILED"


def test_failed_registration_leaves_no_session(api, redis):
    assert register(api).status_code == 201
    api.cookies.clear()
    sessions_before = dict(redis.data)

    assert register(api).status_code == 400
    assert redis.data == sessions_before
