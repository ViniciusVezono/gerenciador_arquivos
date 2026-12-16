from contextlib import nullcontext
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from loguru import logger
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.deps import get_user_repository_factory
from app.core.csrf import CSRF_HEADER, csrf_token_for
from app.core.security import (
    SESSION_COOKIE,
    get_password_change_limiter,
    get_password_reset_limiter,
    get_password_reset_store,
)
from app.domain.user import account, password_reset
from app.domain.user.service import AuthService
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.password_reset_store import PasswordResetStore
from app.infrastructure.cache.session_store import SessionStore
from app.infrastructure.persistence.repositories.user import SQLAlchemyUserRepository
from app.main import app
from tests.api.test_auth import LOGIN, api, redis, register  # noqa: F401  (fixtures)

OLD = LOGIN["password"]
NEW = "outra-senha-segura"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        password_reset, "send_password_reset_email", lambda to, link: sent.append(link)
    )
    return sent


@pytest.fixture
def client(api, db, redis, outbox):  # noqa: F811
    app.dependency_overrides[get_user_repository_factory] = lambda: (
        lambda: nullcontext(SQLAlchemyUserRepository(db))
    )
    app.dependency_overrides[get_password_reset_store] = lambda: PasswordResetStore(redis)
    for dependency, prefix in (
        (get_password_reset_limiter, "password_reset_requests"),
        (get_password_change_limiter, "password_change_attempts"),
    ):
        app.dependency_overrides[dependency] = lambda prefix=prefix: LoginLimiter(
            redis, prefix=prefix
        )
    assert register(api).status_code == 201
    return api


def change(client, current=OLD, new=NEW):
    return client.post(
        "/auth/change-password", json={"current_password": current, "new_password": new}
    )


def login(client, password):
    return client.post("/auth/login", json={"email": LOGIN["email"], "password": password})


def me_with(client, token):
    other = TestClient(app, cookies={SESSION_COOKIE: token})
    return other.get("/auth/me").status_code


def new_reset_token(client, outbox):
    response = client.post("/auth/forgot-password", json={"email": LOGIN["email"]})
    assert response.status_code == 202
    return parse_qs(urlsplit(outbox[-1]).query)["token"][0]


def reset(client, token, password="senha-do-link-123"):
    return client.post("/auth/reset-password", json={"token": token, "password": password})


def test_get_me_returns_only_public_fields(client):
    response = client.get("/auth/me")
    assert response.status_code == 200
    assert set(response.json()) == {"id", "name", "email"}


def test_patch_me_changes_the_name(client):
    response = client.patch("/auth/me", json={"name": "  Ana Maria  "})

    assert response.status_code == 200
    assert response.json()["name"] == "Ana Maria"
    assert client.get("/auth/me").json()["name"] == "Ana Maria"


def test_patch_me_accepts_80_characters(client):
    assert client.patch("/auth/me", json={"name": "a" * 80}).status_code == 200


@pytest.mark.parametrize("name", ["", "   ", "a" * 81])
def test_patch_me_refuses_invalid_names(client, name):
    before = client.get("/auth/me").json()
    response = client.patch("/auth/me", json={"name": name})

    assert (response.status_code, response.json()["code"]) == (400, "INVALID_NAME")
    assert client.get("/auth/me").json() == before


def test_patch_me_ignores_other_fields(client):
    response = client.patch(
        "/auth/me", json={"name": "Ana", "email": "outro@exemplo.com", "password_hash": "x"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == LOGIN["email"]
    assert login(client, OLD).status_code == 200


def test_patch_me_changes_only_the_session_owner(client):
    first = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    assert register(client, email="bia@exemplo.com").status_code == 201
    assert client.patch("/auth/me", json={"name": "Bia Nova"}).status_code == 200

    other = TestClient(app, cookies={SESSION_COOKIE: first})
    assert other.get("/auth/me").json()["name"] != "Bia Nova"


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/auth/me", None),
        ("PATCH", "/auth/me", {"name": "Ana"}),
        ("POST", "/auth/change-password", {"current_password": OLD, "new_password": NEW}),
    ],
)
def test_requires_a_session(client, method, path, body):
    client.cookies.clear()
    response = client.request(method, path, json=body)
    assert (response.status_code, response.json()["code"]) == (401, "SESSION_INVALID")


@pytest.mark.parametrize("token", [None, "errado"])
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("PATCH", "/auth/me", {"name": "Invasor"}),
        ("POST", "/auth/change-password", {"current_password": OLD, "new_password": NEW}),
    ],
)
def test_writes_require_csrf(client, method, path, body, token):
    client.event_hooks["request"].clear()
    headers = {CSRF_HEADER: token} if token else {}

    response = client.request(method, path, json=body, headers=headers)
    assert (response.status_code, response.json()["code"]) == (403, "CSRF_INVALID")
    assert client.get("/auth/me").json()["name"] != "Invasor"
    assert login(client, OLD).status_code == 200


def test_change_password(client):
    assert change(client).status_code == 200
    client.cookies.clear()
    assert login(client, OLD).status_code == 401
    assert login(client, NEW).status_code == 200


def test_change_gives_the_caller_a_new_session_and_csrf_token(client):
    before = client.cookies[SESSION_COOKIE]
    response = change(client)

    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 1
    after = cookies[0].split(";")[0].split("=", 1)[1]
    assert after != before
    assert response.json() == {"csrf_token": csrf_token_for(after)}
    assert response.headers["cache-control"] == "no-store"
    assert me_with(client, before) == 401
    assert me_with(client, after) == 200


def test_change_ends_the_other_sessions_of_the_user_only(client):
    first = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    assert register(client, email="bia@exemplo.com").status_code == 201
    someone_else = client.cookies[SESSION_COOKIE]
    client.cookies.clear()
    assert login(client, OLD).status_code == 200

    assert change(client).status_code == 200
    assert me_with(client, first) == 401
    assert me_with(client, someone_else) == 200


def test_wrong_current_password_changes_nothing(client):
    token = client.cookies[SESSION_COOKIE]
    response = change(client, "senha-errada")

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Senha atual incorreta.",
        "code": "INVALID_CURRENT_PASSWORD",
    }
    assert me_with(client, token) == 200
    assert login(client, OLD).status_code == 200


@pytest.mark.parametrize("current", ["", "a" * 5000])
def test_empty_or_huge_current_password_is_wrong(client, current):
    assert change(client, current).json()["code"] == "INVALID_CURRENT_PASSWORD"


@pytest.mark.parametrize("new", ["", "1234567", "a" * 129])
def test_new_password_length_is_enforced_without_spending_attempts(client, redis, new):  # noqa: F811
    for _ in range(7):
        response = change(client, new=new)
        assert (response.status_code, response.json()["code"]) == (400, "INVALID_PASSWORD")
    assert not [k for k in redis.data if k.startswith("password_change_attempts:")]


@pytest.mark.parametrize("new", ["a" * 8, "a" * 128])
def test_new_password_length_limits_are_accepted(client, new):
    assert change(client, new=new).status_code == 200


def test_sixth_attempt_is_429_with_retry_after_even_if_correct(client, redis):  # noqa: F811
    for _ in range(5):
        assert change(client, "senha-errada").status_code == 400

    redis.now += 30
    response = change(client)
    assert (response.status_code, response.json()["code"]) == (429, "TOO_MANY_ATTEMPTS")
    assert response.headers["retry-after"] == "870"
    assert (
        response.json()["detail"]
        == "Muitas tentativas de troca de senha. Tente de novo em 15 minutos."
    )


def test_change_works_again_when_the_window_expires(client, redis, monkeypatch):  # noqa: F811
    from app.core.security import get_session_store

    app.dependency_overrides[get_session_store] = lambda: SessionStore(redis, 5000)
    client.cookies.clear()
    assert login(client, OLD).status_code == 200
    for _ in range(5):
        change(client, "senha-errada")

    redis.now += 900
    assert change(client).status_code == 200


def test_new_session_does_not_reset_the_user_limit(client):
    for _ in range(5):
        change(client, "senha-errada")
    client.cookies.clear()
    assert login(client, OLD).status_code == 200
    assert change(client).status_code == 429


def test_user_limit_holds_from_another_ip(client):
    for _ in range(5):
        change(client, "senha-errada")
    token = client.cookies[SESSION_COOKIE]

    async def from_other_ip(scope, receive, send):
        await app({**scope, "client": ("10.0.0.9", 1234)}, receive, send)

    other = TestClient(
        from_other_ip,
        cookies={SESSION_COOKIE: token},
        headers={CSRF_HEADER: csrf_token_for(token)},
    )
    assert change(other).status_code == 429


def test_ip_limit_holds_across_accounts(client):
    for _ in range(5):
        change(client, "senha-errada")
    client.cookies.clear()
    assert register(client, email="bia@exemplo.com").status_code == 201
    assert change(client).status_code == 429


def test_attempt_is_counted_before_the_password_is_checked(client, monkeypatch):
    """Requisições que chegam enquanto outras ainda conferem a senha já contam."""
    real = account.verify_password
    nested = []

    def verify_and_let_others_in(password, stored):
        if len(nested) < 5:
            nested.append(None)
            index = len(nested) - 1
            nested[index] = change(client, "senha-errada").status_code
        return real(password, stored)

    monkeypatch.setattr(account, "verify_password", verify_and_let_others_in)
    outer = change(client, "senha-errada")

    assert outer.status_code == 400
    assert sorted(nested) == [400, 400, 400, 400, 429]


def test_success_clears_the_user_counter_and_keeps_the_ip_failures(client, redis):  # noqa: F811
    for _ in range(4):
        change(client, "senha-errada")
    assert change(client).status_code == 200

    keys = {k: redis.get(k) for k in redis.data if k.startswith("password_change_attempts:")}
    assert [k.split(":")[1] for k in keys] == ["ip"]
    assert list(keys.values()) == ["4"]


def test_pending_reset_links_die_with_the_change(client, outbox):
    token = new_reset_token(client, outbox)
    assert change(client).status_code == 200

    assert reset(client, token).json()["code"] == "INVALID_RESET_TOKEN"
    assert login(client, NEW).status_code == 200


def test_link_created_while_the_password_is_being_saved_dies_too(client, outbox, monkeypatch):
    real = SQLAlchemyUserRepository.update_password_hash
    tokens = []

    def link_then_update(self, *args, **kwargs):
        tokens.append(new_reset_token(client, outbox))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(SQLAlchemyUserRepository, "update_password_hash", link_then_update)
    assert change(client).status_code == 200
    monkeypatch.undo()

    assert reset(client, tokens[0]).json()["code"] == "INVALID_RESET_TOKEN"


def test_login_with_the_old_password_racing_the_change_gets_no_session(client, monkeypatch):
    """O login confere a senha antiga, a troca termina, e só então ele cria a sessão."""
    owner = TestClient(app, cookies={SESSION_COOKIE: client.cookies[SESSION_COOKIE]})
    owner.headers[CSRF_HEADER] = csrf_token_for(client.cookies[SESSION_COOKIE])
    client.cookies.clear()
    real = AuthService.authenticate
    inner = []

    def authenticate_then_change(self, email, password):
        user = real(self, email, password)
        inner.append(change(owner))
        return user

    monkeypatch.setattr(AuthService, "authenticate", authenticate_then_change)
    response = login(client, OLD)

    assert inner[0].status_code == 200
    assert (response.status_code, response.json()["code"]) == (401, "INVALID_CREDENTIALS")
    assert SESSION_COOKIE not in client.cookies


def test_login_with_the_old_password_completed_before_the_commit_is_ended(client, monkeypatch):
    """O login inteiro cabe entre o primeiro encerramento e a gravação do hash novo."""
    owner = client.cookies[SESSION_COOKIE]
    real = SQLAlchemyUserRepository.update_password_hash
    intruder = TestClient(app)
    seen = []

    def login_then_update(self, *args, **kwargs):
        seen.append(login(intruder, OLD).status_code)
        seen.append(intruder.cookies[SESSION_COOKIE])
        seen.append(me_with(client, seen[1]))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(SQLAlchemyUserRepository, "update_password_hash", login_then_update)
    assert change(client).status_code == 200

    assert [seen[0], seen[2]] == [200, 200]
    assert me_with(client, seen[1]) == 401
    assert me_with(client, owner) == 401


def test_reset_that_finishes_during_the_change_wins(client, outbox, monkeypatch):
    token = new_reset_token(client, outbox)
    real = account.hash_password
    inner = []

    def reset_then_hash(password):
        if not inner:
            inner.append(reset(client, token))
        return real(password)

    monkeypatch.setattr(account, "hash_password", reset_then_hash)
    response = change(client)

    assert inner[0].status_code == 204
    assert (response.status_code, response.json()["code"]) == (400, "INVALID_CURRENT_PASSWORD")
    client.cookies.clear()
    assert login(client, NEW).status_code == 401
    assert login(client, "senha-do-link-123").status_code == 200


def test_reset_right_after_the_commit_leaves_no_session(client, monkeypatch):
    real = SessionStore.create

    def create_then_other_password_wins(self, user_id):
        token = real(self, user_id)
        monkeypatch.setattr(
            SQLAlchemyUserRepository, "get_password_hash", lambda self, id: "outro-hash"
        )
        return token

    monkeypatch.setattr(SessionStore, "create", create_then_other_password_wins)
    response = change(client)

    assert response.json() == {"csrf_token": None}
    assert "Max-Age=0" in response.headers["set-cookie"]


@pytest.mark.parametrize("current", [OLD, "senha-errada"])
def test_redis_not_writing_is_503_for_right_and_wrong_password(client, monkeypatch, current):
    def down(*args, **kwargs):
        raise RedisConnectionError()

    monkeypatch.setattr(SessionStore, "end_all", down)
    monkeypatch.setattr(SessionStore, "check_writable", down)
    response = change(client, current)

    assert (response.status_code, response.json()["code"]) == (503, "SERVICE_UNAVAILABLE")
    monkeypatch.undo()
    assert login(client, OLD).status_code == 200


@pytest.mark.parametrize("method,path", [("GET", "/auth/me"), ("PATCH", "/auth/me"),
                                         ("POST", "/auth/change-password")])
def test_redis_down_is_503(client, redis, monkeypatch, method, path):  # noqa: F811
    def down(*args, **kwargs):
        raise RedisConnectionError()

    monkeypatch.setattr(redis, "getex", down)
    body = {"name": "Ana", "current_password": OLD, "new_password": NEW}
    response = client.request(method, path, json=None if method == "GET" else body)
    assert (response.status_code, response.json()["code"]) == (503, "SERVICE_UNAVAILABLE")


def test_redis_failing_after_the_commit_reports_success_without_session(client, monkeypatch):
    def down(*args, **kwargs):
        raise RedisConnectionError()

    monkeypatch.setattr(SessionStore, "create", down)
    response = change(client)

    assert (response.status_code, response.json()) == (200, {"csrf_token": None})
    assert "Max-Age=0" in response.headers["set-cookie"]
    monkeypatch.undo()
    client.cookies.clear()
    assert login(client, NEW).status_code == 200


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("PATCH", "/auth/me", {}),
        ("PATCH", "/auth/me", {"name": {"valor": "vazou-123"}}),
        ("POST", "/auth/change-password", {"current_password": "vazou-123"}),
        ("POST", "/auth/change-password", {"current_password": OLD, "new_password": ["vazou-123"]}),
        ("POST", "/auth/change-password", {"current_password": OLD, "new_password": "vazou-123\x00"}),
    ],
)
def test_422_does_not_echo_values(client, method, path, body):
    response = client.request(method, path, json=body)

    assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR")
    assert "vazou-123" not in response.text
    assert OLD not in response.text


def test_passwords_stay_out_of_the_logs(client):
    lines = []
    sink = logger.add(lines.append, level="DEBUG")
    try:
        change(client, "atual-errada-segredo", "nova-recusada-segredo")
        change(client, OLD, "curta7!")
        change(client)
    finally:
        logger.remove(sink)

    text = "".join(lines)
    assert "alterada" in text
    for secret in ("atual-errada-segredo", "nova-recusada-segredo", "curta7!", OLD, NEW):
        assert secret not in text
