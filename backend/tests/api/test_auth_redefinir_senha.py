from contextlib import contextmanager, nullcontext
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from loguru import logger
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.deps import get_user_repository_factory
from app.core.config import Settings, settings
from app.core.security import (
    SESSION_COOKIE,
    get_login_limiter,
    get_password_reset_limiter,
    get_password_reset_store,
    get_session_store,
)
from app.domain.user import password_reset
from app.domain.user.service import AuthService
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.password_reset_store import TOKEN_TTL_SECONDS, PasswordResetStore
from app.infrastructure.cache.session_store import SessionStore
from app.infrastructure.persistence.repositories.user import SQLAlchemyUserRepository
from app.main import app
from app.models import User
from tests.api.test_auth import LOGIN, api, redis, register  # noqa: F401  (fixtures)

EMAIL = LOGIN["email"]
NEW_PASSWORD = "outra-senha-segura"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        password_reset, "send_password_reset_email", lambda to, link: sent.append((to, link))
    )
    return sent


@pytest.fixture
def client(api, db, redis, outbox):  # noqa: F811
    app.dependency_overrides[get_user_repository_factory] = lambda: (
        lambda: nullcontext(SQLAlchemyUserRepository(db))
    )
    app.dependency_overrides[get_password_reset_store] = lambda: PasswordResetStore(redis)
    app.dependency_overrides[get_password_reset_limiter] = lambda: LoginLimiter(
        redis, prefix="password_reset_requests"
    )
    assert register(api).status_code == 201
    return api


def forgot(client, email=EMAIL, **kwargs):
    return client.post("/auth/forgot-password", json={"email": email}, **kwargs)


def reset(client, token, password=NEW_PASSWORD, **kwargs):
    return client.post("/auth/reset-password", json={"token": token, "password": password}, **kwargs)


def new_token(client, outbox):
    assert forgot(client).status_code == 202
    return parse_qs(urlsplit(outbox[-1][1]).query)["token"][0]


def login(client, password):
    return client.post("/auth/login", json={"email": EMAIL, "password": password})


def test_full_flow_changes_the_password(client, outbox):
    token = new_token(client, outbox)

    assert outbox[-1][0] == EMAIL
    assert reset(client, token).status_code == 204
    assert login(client, LOGIN["password"]).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200


def test_response_is_the_same_for_unknown_email(client, outbox, redis):  # noqa: F811
    known = forgot(client)
    unknown = forgot(client, "ninguem@exemplo.com")

    assert known.status_code == unknown.status_code == 202
    assert known.content == unknown.content
    assert known.headers == unknown.headers
    assert [to for to, _ in outbox] == [EMAIL]
    assert len([k for k in redis.data if k.startswith("password_reset:")]) == 1


def test_email_is_normalized(client, outbox):
    assert forgot(client, "  ANA@Exemplo.COM ").status_code == 202
    assert [to for to, _ in outbox] == [EMAIL]


def test_invalid_email_format_is_refused(client, outbox):
    response = forgot(client, "sem-arroba")

    assert (response.status_code, response.json()["code"]) == (400, "INVALID_EMAIL")
    assert outbox == []


def test_smtp_failure_does_not_change_the_response(client, monkeypatch):
    def broken(to, link):
        raise OSError(f"falhou para {to} {link}")

    monkeypatch.setattr(password_reset, "send_password_reset_email", broken)
    assert forgot(client).status_code == 202


def test_database_failure_in_background_does_not_change_the_response(client):
    @contextmanager
    def broken():
        raise RuntimeError("banco fora")
        yield

    app.dependency_overrides[get_user_repository_factory] = lambda: broken
    assert forgot(client).status_code == 202


def test_link_uses_the_configured_url_and_ignores_the_host_header(client, outbox, monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://app.exemplo.test")
    headers = {"Host": "atacante.test", "X-Forwarded-Host": "atacante.test"}

    assert forgot(client, headers=headers).status_code == 202
    assert outbox[-1][1].startswith("https://app.exemplo.test/redefinir-senha?token=")
    assert "atacante" not in outbox[-1][1]


@pytest.mark.parametrize("url", ["", "localhost:3000", "javascript:alert(1)", "http://x/?a=1"])
def test_frontend_url_must_be_absolute_http(required_env, url):
    with pytest.raises(ValidationError):
        Settings(FRONTEND_URL=url, _env_file=None)


def test_frontend_url_drops_the_trailing_slash(required_env):
    assert Settings(FRONTEND_URL="http://x:3000/", _env_file=None).FRONTEND_URL == "http://x:3000"


def test_redis_keeps_only_the_hash_of_the_token_for_30_minutes(client, outbox, redis):  # noqa: F811
    token = new_token(client, outbox)

    key = PasswordResetStore._key(token)
    assert token not in str(redis.data)
    assert TOKEN_TTL_SECONDS == 30 * 60
    assert redis.ttl(key) == TOKEN_TTL_SECONDS


def test_token_works_just_before_expiring(client, outbox, redis):  # noqa: F811
    token = new_token(client, outbox)
    redis.now += TOKEN_TTL_SECONDS - 1
    assert reset(client, token).status_code == 204


def test_expired_token_is_refused(client, outbox, redis):  # noqa: F811
    token = new_token(client, outbox)
    redis.now += TOKEN_TTL_SECONDS

    response = reset(client, token)
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_RESET_TOKEN")


def test_used_token_is_refused(client, outbox):
    token = new_token(client, outbox)
    assert reset(client, token).status_code == 204

    response = reset(client, token, "mais-uma-senha")
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_RESET_TOKEN")
    assert login(client, NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize("token", ["", "inventado", "a" * 5000])
def test_unknown_token_is_refused(client, token):
    response = reset(client, token)
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_RESET_TOKEN")


def test_other_links_of_the_user_die_with_the_first_reset(client, outbox):
    first = new_token(client, outbox)
    second = new_token(client, outbox)

    assert reset(client, second).status_code == 204
    assert reset(client, first).json()["code"] == "INVALID_RESET_TOKEN"


@pytest.mark.parametrize("same_link", [True, False])
def test_two_resets_past_the_first_check_only_one_wins(client, outbox, monkeypatch, same_link):
    """As duas requisições passam pela triagem antes de qualquer uma consumir."""
    first = new_token(client, outbox)
    second = first if same_link else new_token(client, outbox)
    real_hash = password_reset.hash_password
    inner = []

    def hash_and_let_the_other_finish(password):
        if not inner:
            inner.append(None)
            inner[0] = reset(client, second, "senha-da-segunda")
        return real_hash(password)

    monkeypatch.setattr(password_reset, "hash_password", hash_and_let_the_other_finish)
    outer = reset(client, first, "senha-da-primeira")

    assert inner[0].status_code == 204
    assert (outer.status_code, outer.json()["code"]) == (400, "INVALID_RESET_TOKEN")
    assert login(client, "senha-da-segunda").status_code == 200


@pytest.mark.parametrize("password", ["1234567", "a" * 129, ""])
def test_refused_password_does_not_spend_the_token(client, outbox, password):
    token = new_token(client, outbox)

    response = reset(client, token, password)
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_PASSWORD")
    if password:
        assert password not in response.text
    assert reset(client, token).status_code == 204


@pytest.mark.parametrize("password", ["a" * 8, "a" * 128])
def test_password_length_limits_are_accepted(client, outbox, password):
    assert reset(client, new_token(client, outbox), password).status_code == 204


def test_reset_ends_every_session_of_the_user_and_no_other(client, outbox):
    first = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    assert login(client, LOGIN["password"]).status_code == 200
    second = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    assert register(client, email="bia@exemplo.com").status_code == 201
    other = client.cookies[SESSION_COOKIE]
    client.cookies.clear()

    assert reset(client, new_token(client, outbox)).status_code == 204

    def me(token):
        client.cookies.clear()
        client.cookies.set(SESSION_COOKIE, token)
        return client.get("/auth/me").status_code

    assert [me(first), me(second), me(other)] == [401, 401, 200]

    client.cookies.clear()
    assert login(client, NEW_PASSWORD).status_code == 200
    assert client.get("/auth/me").status_code == 200


def test_session_stored_before_epochs_still_works_and_is_ended_by_a_reset(redis):  # noqa: F811
    sessions = SessionStore(redis, 100)
    redis.set(SessionStore._key("antigo"), "usuario-1", ex=100)

    assert sessions.get_user_id("antigo") == "usuario-1"
    sessions.end_all("usuario-1")
    assert sessions.get_user_id("antigo") is None


def test_login_with_the_old_password_racing_a_reset_gets_no_session(client, outbox, monkeypatch):
    token = new_token(client, outbox)
    client.cookies.clear()
    real = AuthService.authenticate
    inner = []

    def authenticate_then_reset(self, email, password):
        user = real(self, email, password)
        inner.append(reset(client, token))
        return user

    monkeypatch.setattr(AuthService, "authenticate", authenticate_then_reset)
    response = login(client, LOGIN["password"])

    assert inner[0].status_code == 204
    assert (response.status_code, response.json()["code"]) == (401, "INVALID_CREDENTIALS")
    assert SESSION_COOKIE not in client.cookies


@pytest.mark.parametrize("email", [EMAIL, "ninguem@exemplo.com"])
def test_sixth_request_in_15_minutes_is_429_with_retry_after(client, redis, email):  # noqa: F811
    for _ in range(5):
        assert forgot(client, email).status_code == 202

    redis.now += 60
    response = forgot(client, email)
    assert (response.status_code, response.json()["code"]) == (429, "TOO_MANY_ATTEMPTS")
    assert response.headers["retry-after"] == "840"
    assert response.json()["detail"] == "Muitos pedidos. Tente de novo em 14 minutos."

    redis.now += 840
    assert forgot(client, email).status_code == 202


def test_blocked_request_sends_nothing(client, outbox):
    for _ in range(6):
        forgot(client)
    assert len(outbox) == 5


def test_limit_is_per_email_and_per_ip(client, redis):  # noqa: F811
    for n in range(5):
        assert forgot(client, f"p{n}@exemplo.com").status_code == 202
    assert forgot(client, "p9@exemplo.com").status_code == 429

    async def from_other_ip(scope, receive, send):
        await app({**scope, "client": ("10.0.0.9", 1234)}, receive, send)

    other_ip = TestClient(from_other_ip)
    assert forgot(other_ip, "p9@exemplo.com").status_code == 202


def test_reset_requests_and_logins_have_separate_counters(client):
    for _ in range(6):
        forgot(client)
    assert login(client, LOGIN["password"]).status_code == 200


@pytest.mark.parametrize("origin", ["http://site-malicioso.test", "null"])
def test_foreign_origin_is_refused(client, outbox, origin):
    token = new_token(client, outbox)
    headers = {"Origin": origin}

    assert forgot(client, headers=headers).json()["code"] == "ORIGIN_NOT_ALLOWED"
    assert reset(client, token, headers=headers).json()["code"] == "ORIGIN_NOT_ALLOWED"
    assert len(outbox) == 1
    assert reset(client, token, headers={"Origin": "http://localhost:3000"}).status_code == 204


@pytest.mark.parametrize(
    "path,body",
    [
        ("/auth/forgot-password", {}),
        ("/auth/forgot-password", {"email": ["valor-secreto"]}),
        ("/auth/reset-password", {"password": "valor-secreto"}),
        ("/auth/reset-password", {"token": "valor-secreto"}),
        ("/auth/reset-password", {"token": "t", "password": "valor-secreto\x00"}),
    ],
)
def test_validation_errors_are_422_without_the_values(client, path, body):
    response = client.post(path, json=body)

    assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR")
    assert "valor-secreto" not in response.text


class DownRedis:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise RedisConnectionError("fora")

        return fail


@pytest.mark.parametrize("email", [EMAIL, "ninguem@exemplo.com"])
def test_forgot_is_503_with_redis_down(client, outbox, email):
    app.dependency_overrides[get_password_reset_limiter] = lambda: LoginLimiter(DownRedis())

    response = forgot(client, email)
    assert (response.status_code, response.json()["code"]) == (503, "SERVICE_UNAVAILABLE")
    assert outbox == []


def test_reset_is_503_with_redis_down_and_password_is_unchanged(client, outbox):
    token = new_token(client, outbox)
    app.dependency_overrides[get_password_reset_store] = lambda: PasswordResetStore(DownRedis())

    response = reset(client, token)
    assert (response.status_code, response.json()["code"]) == (503, "SERVICE_UNAVAILABLE")
    assert login(client, LOGIN["password"]).status_code == 200


def test_reset_succeeds_if_only_the_second_session_cleanup_fails(client, outbox):
    token = new_token(client, outbox)
    app.dependency_overrides[get_session_store] = lambda: SessionStore(DownRedis(), 100)

    assert reset(client, token).status_code == 204


def test_token_and_password_never_reach_the_logs(client, outbox, monkeypatch):
    lines = []
    sink = logger.add(lines.append, level="DEBUG")
    try:
        token = new_token(client, outbox)
        reset(client, token, "curta-7")
        reset(client, token)
        reset(client, token)

        def broken(to, link):
            outbox.append((to, link))
            raise OSError(f"falhou para {to} {link}")

        monkeypatch.setattr(password_reset, "send_password_reset_email", broken)
        failed_token = new_token(client, outbox)
    finally:
        logger.remove(sink)

    text = "".join(lines)
    assert "Falha ao enviar o link de redefinição de senha: OSError" in text
    for secret in (token, failed_token, "curta-7", NEW_PASSWORD, EMAIL):
        assert secret not in text


def test_smtp_message_has_the_link(monkeypatch):
    from app.infrastructure.email import smtp

    sent = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def send_message(self, message, from_addr, to_addrs):
            sent.append((message, from_addr, to_addrs))

    monkeypatch.setattr(smtp, "SMTP", FakeSMTP)
    smtp.send_password_reset_email(EMAIL, "http://front/redefinir-senha?token=abc")

    message, from_addr, to_addrs = sent[0]
    assert from_addr == settings.SMTP_FROM
    assert to_addrs == [EMAIL]
    assert "http://front/redefinir-senha?token=abc" in message.get_content()


@pytest.mark.parametrize(
    "email",
    [f"a{c}b@exemplo.com" for c in '<>()[],;:"\\'] + ["<ana@exemplo.com>", "(1)ana@exemplo.com"],
)
def test_address_syntax_is_refused_on_register_and_forgot(client, outbox, email):
    assert register(client, email=email).json()["code"] == "INVALID_EMAIL"
    assert forgot(client, email).json()["code"] == "INVALID_EMAIL"
    assert outbox == []


@pytest.mark.parametrize("to", ["<ana@exemplo.com>", "a<ana@exemplo.com>", "(1)ana@exemplo.com"])
def test_smtp_refuses_a_stored_address_that_reads_as_another(monkeypatch, to):
    from app.infrastructure.email import smtp

    def unexpected(*args, **kwargs):
        raise AssertionError("não deveria conectar")

    monkeypatch.setattr(smtp, "SMTP", unexpected)
    with pytest.raises(ValueError):
        smtp.send_password_reset_email(to, "http://front/link")


def test_reset_clears_the_login_limit_of_the_email_but_not_of_the_ip(client, outbox, redis):  # noqa: F811
    token = new_token(client, outbox)
    for _ in range(5):
        assert login(client, "senha-errada").status_code == 401
    assert login(client, LOGIN["password"]).status_code == 429
    email_key, ip_key = LoginLimiter._keys(EMAIL, "desconhecido")
    ip_count = redis.get(ip_key)

    assert reset(client, token).status_code == 204

    assert email_key not in redis.data
    assert redis.get(ip_key) == ip_count
    # O IP continua bloqueado; de outro IP, a senha nova entra na hora
    assert login(client, NEW_PASSWORD).status_code == 429

    async def from_other_ip(scope, receive, send):
        await app({**scope, "client": ("10.0.0.9", 1234)}, receive, send)

    assert login(TestClient(from_other_ip), NEW_PASSWORD).status_code == 200


def test_refused_reset_does_not_clear_the_login_limit(client, outbox, redis):  # noqa: F811
    token = new_token(client, outbox)
    for _ in range(5):
        login(client, "senha-errada")

    assert reset(client, token, "curta").status_code == 400
    assert reset(client, "inventado").status_code == 400
    assert redis.get(LoginLimiter._keys(EMAIL, "desconhecido")[0]) == "5"


def test_reset_succeeds_if_clearing_the_login_limit_fails(client, outbox):
    token = new_token(client, outbox)
    app.dependency_overrides[get_login_limiter] = lambda: LoginLimiter(DownRedis())

    assert reset(client, token).status_code == 204
