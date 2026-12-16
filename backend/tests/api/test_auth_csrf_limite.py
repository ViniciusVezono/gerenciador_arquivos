"""T05: token CSRF por sessão, limite de tentativas de login e login com o Redis fora."""
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.core.csrf import CSRF_HEADER, csrf_token_for
from app.core.security import SESSION_COOKIE, get_current_user, get_login_limiter
from app.infrastructure.cache.login_limiter import WINDOW_SECONDS, LoginLimiter
from app.main import app
from app.models import User
from tests.api.test_auth import (  # noqa: F401
    LOGIN,
    FakeRedis,
    api,
    image_file,
    redis,
    register,
)

WRONG = {**LOGIN, "password": "senha-errada"}


@pytest.fixture
def logged(api):
    assert register(api).status_code == 201
    api.event_hooks["request"].clear()  # aqui o header é controlado pelo teste
    return api


def token_headers(client):
    return {CSRF_HEADER: client.get("/auth/csrf").json()["csrf_token"]}


def login(api, payload=LOGIN):
    return api.post("/auth/login", json=payload)


# CSRF


@pytest.mark.parametrize(
    "headers",
    [{}, {CSRF_HEADER: ""}, {CSRF_HEADER: "errado"}, {CSRF_HEADER: csrf_token_for("outra")}],
    ids=["sem-header", "vazio", "errado", "de-outra-sessao"],
)
def test_writes_without_a_valid_token_are_403(logged, db, headers):
    created = logged.post("/images/", files=image_file(), headers=token_headers(logged))
    assert created.status_code == 201

    responses = [
        logged.post("/images/", files=image_file(), headers=headers),
        logged.delete(f"/images/{created.json()['id']}", headers=headers),
        logged.post("/auth/logout", headers=headers),
    ]

    for response in responses:
        assert response.status_code == 403
        assert response.json()["code"] == "CSRF_INVALID"
    assert len(logged.get("/images/").json()) == 1
    assert logged.get("/auth/me").status_code == 200


def test_writes_with_the_session_token_work(logged):
    headers = token_headers(logged)
    created = logged.post("/images/", files=image_file(), headers=headers)

    assert created.status_code == 201
    assert logged.delete(f"/images/{created.json()['id']}", headers=headers).status_code == 204
    assert logged.post("/auth/logout", headers=headers).status_code == 204
    assert logged.get("/auth/me").status_code == 401


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_every_unsafe_method_is_checked(logged, method):
    from fastapi import Depends

    routes = list(app.router.routes)
    app.add_api_route(
        "/_teste_csrf",
        lambda user_id=Depends(get_current_user): {"ok": True},
        methods=[method],
    )
    try:
        assert logged.request(method, "/_teste_csrf").status_code == 403
        ok = logged.request(method, "/_teste_csrf", headers=token_headers(logged))
        assert ok.status_code == 200
    finally:
        app.router.routes[:] = routes


def test_every_unsafe_route_is_known_to_be_protected():
    """Rota de escrita nova precisa usar get_current_user ou entrar aqui de propósito."""
    checked_otherwise = {
        "/auth/register",
        "/auth/login",
        "/auth/logout",
        # Sem sessão: conferem a origem; a redefinição é autorizada pelo token do e-mail
        "/auth/forgot-password",
        "/auth/reset-password",
    }
    for route in app.routes:
        methods = getattr(route, "methods", set()) & {"POST", "PUT", "PATCH", "DELETE"}
        if not methods or route.path in checked_otherwise:
            continue
        calls = [d.call for d in route.dependant.dependencies]
        assert get_current_user in calls, route.path


def test_csrf_endpoint_needs_a_session_and_is_not_cached(api):
    assert api.get("/auth/csrf").status_code == 401

    register(api)
    response = api.get("/auth/csrf")
    assert response.json() == {"csrf_token": csrf_token_for(api.cookies[SESSION_COOKIE])}
    assert response.headers["cache-control"] == "no-store"


def test_token_changes_on_login(logged):
    old = token_headers(logged)
    assert login(logged).status_code == 200

    assert token_headers(logged) != old
    assert logged.post("/images/", files=image_file(), headers=old).status_code == 403


def test_no_session_is_still_401(api):
    assert api.post("/images/", files=image_file()).status_code == 401


def test_logout_without_cookie_does_not_touch_the_cookie(api):
    response = api.post("/auth/logout")

    assert response.status_code == 204
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("path", ["/auth/login", "/auth/register"])
@pytest.mark.parametrize("origin", ["http://site-malicioso.test", "null"])
def test_login_and_register_reject_foreign_origins(api, db, redis, path, origin):
    body = {"name": "Ana", **LOGIN}
    response = api.post(path, json=body, headers={"Origin": origin})

    assert response.status_code == 403
    assert response.json()["code"] == "ORIGIN_NOT_ALLOWED"
    assert db.query(User).count() == 0
    assert redis.data == {}


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://testserver"])
def test_listed_and_same_origin_are_accepted(api, origin):
    body = {"name": "Ana", **LOGIN}
    assert api.post("/auth/register", json=body, headers={"Origin": origin}).status_code == 201


# Limite de tentativas


def test_sixth_attempt_is_429_even_with_the_right_password(logged):
    for _ in range(5):
        assert login(logged, WRONG).status_code == 401

    response = login(logged)

    assert response.status_code == 429
    assert response.headers["retry-after"] == str(WINDOW_SECONDS)
    assert response.json() == {
        "detail": "Muitas tentativas de login. Tente de novo em 15 minutos.",
        "code": "TOO_MANY_ATTEMPTS",
    }
    assert "set-cookie" not in response.headers


def test_right_password_works_after_the_window_and_blocked_tries_do_not_extend_it(api, redis):
    register(api)
    redis.data.clear()
    for _ in range(5):
        login(api, WRONG)

    redis.now += WINDOW_SECONDS - 10
    response = login(api)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "10"

    redis.now += 10
    assert login(api).status_code == 200


def test_limit_by_email_holds_across_ips_and_spellings(redis):
    limiter = LoginLimiter(redis)
    for n in range(5):
        assert limiter.hit("ana@exemplo.com", f"10.0.0.{n}") == 0
    assert limiter.hit("ana@exemplo.com", "10.0.0.99") == WINDOW_SECONDS


def test_email_is_normalized_before_counting(api):
    for _ in range(5):
        login(api, {**WRONG, "email": "  ANA@Exemplo.com "})
    assert login(api, WRONG).status_code == 429


def test_limit_by_ip_holds_across_emails(api):
    for n in range(5):
        assert login(api, {**WRONG, "email": f"p{n}@exemplo.com"}).status_code == 401
    assert login(api, {**WRONG, "email": "p9@exemplo.com"}).status_code == 429


def test_unknown_email_is_limited_like_a_known_one(logged):
    known = [login(logged, WRONG) for _ in range(6)]
    fresh = FakeRedis()  # contadores novos
    app.dependency_overrides[get_login_limiter] = lambda: LoginLimiter(fresh)
    unknown = [login(logged, {**WRONG, "email": "ninguem@exemplo.com"}) for _ in range(6)]

    assert [(r.status_code, r.json()) for r in known] == [(r.status_code, r.json()) for r in unknown]


def test_success_resets_the_email_but_not_the_failures_of_the_ip(api, redis):
    register(api)
    for _ in range(4):
        assert login(api, WRONG).status_code == 401
    assert login(api).status_code == 200

    email_key, ip_key = LoginLimiter._keys(LOGIN["email"], "desconhecido")
    assert email_key not in redis.data
    assert int(redis.data[ip_key][0]) == 4


def test_success_is_settled_in_a_single_call_to_redis():
    class OnlyEval:
        calls = 0

        def eval(self, *args):
            self.calls += 1

    client = OnlyEval()  # qualquer outro comando levantaria AttributeError
    LoginLimiter(client).succeeded("ana@exemplo.com", "10.0.0.1")
    assert client.calls == 1


def test_success_from_an_expired_window_does_not_discount_the_new_one(redis, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("time.monotonic", lambda: clock[0])
    slow, others = LoginLimiter(redis), LoginLimiter(redis)
    assert slow.hit("propria@exemplo.test", "10.0.0.1") == 0

    clock[0] += WINDOW_SECONDS + 5
    redis.now += WINDOW_SECONDS + 5
    for n in range(5):
        assert others.hit(f"alvo{n}@exemplo.test", "10.0.0.1") == 0
    slow.succeeded("propria@exemplo.test", "10.0.0.1")

    assert others.hit("mais-um@exemplo.test", "10.0.0.1") > 0


def test_register_has_no_limit(api):
    for n in range(12):
        assert register(api, email=f"pessoa{n}@exemplo.com").status_code == 201


def test_retry_after_is_readable_by_the_front(logged):
    for _ in range(5):
        login(logged, WRONG)
    response = logged.post("/auth/login", json=LOGIN, headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 429
    assert "Retry-After" in response.headers["access-control-expose-headers"]


# Redis fora


def break_redis(redis, monkeypatch, methods, error=RedisConnectionError):
    def fail(*args, **kwargs):
        raise error("fora do ar")

    for method in methods:
        monkeypatch.setattr(redis, method, fail)


@pytest.mark.parametrize("error", [RedisConnectionError, RedisTimeoutError])
@pytest.mark.parametrize("methods", [("pipeline", "set"), ("set",)], ids=["antes", "no-meio"])
def test_redis_down_answers_the_same_for_right_and_wrong(logged, redis, monkeypatch, error, methods):
    if methods == ("set",):
        # O limite responde e o Redis cai antes da gravação da sessão
        monkeypatch.setattr(LoginLimiter, "hit", lambda *args: 0)
    break_redis(redis, monkeypatch, methods, error)

    right = login(logged)
    wrong = login(logged, WRONG)
    unknown = login(logged, {**LOGIN, "email": "ninguem@exemplo.com"})

    assert right.status_code == 503
    assert right.json()["code"] == "SERVICE_UNAVAILABLE"
    for other in (wrong, unknown):
        assert (other.status_code, other.json()) == (right.status_code, right.json())
    assert all("set-cookie" not in r.headers for r in (right, wrong, unknown))


def test_login_succeeds_if_redis_fails_only_after_the_session_is_written(logged, redis, monkeypatch):
    def fail(*args):
        raise RedisConnectionError("fora do ar")

    monkeypatch.setattr(LoginLimiter, "succeeded", fail)
    break_redis(redis, monkeypatch, ("delete",))

    assert login(logged).status_code == 200
