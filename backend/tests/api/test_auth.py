import io

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db, get_s3_storage
from app.core.config import Settings, settings
from app.core.csrf import CSRF_HEADER, csrf_token_for
from app.core.security import SESSION_COOKIE, get_login_limiter, get_session_store
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.session_store import SessionStore
from app.main import app
from app.models import User

ACCOUNT = {"name": "  Ana  ", "email": "Ana@Exemplo.com", "password": "senha-de-teste"}
LOGIN = {"email": "ana@exemplo.com", "password": "senha-de-teste"}


class FakeRedis:
    """Só o que o SessionStore usa, com relógio controlado pelo teste."""

    def __init__(self):
        self.now = 0
        self.data = {}

    def set(self, key, value, ex, nx=False):
        if nx and self.ttl(key) > 0:
            return None
        self.data[key] = (value, self.now + ex)
        return True

    def ttl(self, key):
        _, expires_at = self.data.get(key, (None, 0))
        if expires_at <= self.now:
            self.data.pop(key, None)
            return -2
        return expires_at - self.now

    def incr(self, key, amount=1):
        value, expires_at = self.data.get(key, (0, float("inf")))
        self.data[key] = (int(value) + amount, expires_at)
        return int(value) + amount

    def decr(self, key):
        return self.incr(key, -1)

    def get(self, key):
        if self.ttl(key) == -2:
            return None
        return str(self.data[key][0])

    def eval(self, script, numkeys, *args):
        """Equivalente em Python dos scripts Lua, cada um num passo só."""
        if numkeys == 1:
            return self._consume_reset_token(*args)
        return self._settle_login_success(*args)

    def _consume_reset_token(self, token_key, epoch_prefix):
        value = self.get(token_key)
        if value is None:
            return None
        self.delete(token_key)
        user_id, _, epoch = value.rpartition(":")
        if (self.get(epoch_prefix + user_id) or "0") != epoch:
            return None
        self.incr(epoch_prefix + user_id)
        return user_id

    def _settle_login_success(self, email_key, ip_key, max_pttl):
        self.data.pop(email_key, None)
        ttl = self.ttl(ip_key)
        # O relógio daqui anda em segundos e só quando o teste manda: folga de 1 s
        if ttl < 0 or (ttl - 1) * 1000 > max_pttl:
            return 0
        if self.incr(ip_key, -1) <= 0:
            self.data.pop(ip_key)
        return 1

    def pipeline(self, transaction=True):
        return FakePipeline(self)

    def getex(self, key, ex):
        value, expires_at = self.data.get(key, (None, 0))
        if value is None or expires_at <= self.now:
            self.data.pop(key, None)
            return None
        self.set(key, value, ex)
        return value

    def delete(self, key):
        self.data.pop(key, None)


class FakePipeline:
    def __init__(self, redis):
        self.redis = redis
        self.commands = []

    def __getattr__(self, name):
        return lambda *args, **kwargs: self.commands.append((name, args, kwargs))

    def execute(self):
        return [getattr(self.redis, n)(*a, **k) for n, a, k in self.commands]


def send_csrf_token(client):
    """Faz o cliente de teste se comportar como o front: manda o token da sessão."""

    def add_header(request):
        token = client.cookies.get(SESSION_COOKIE)
        if token:
            request.headers[CSRF_HEADER] = csrf_token_for(token)

    client.event_hooks["request"].append(add_header)


@pytest.fixture
def redis():
    return FakeRedis()


@pytest.fixture
def api(db, mock_storage, redis):
    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_s3_storage] = lambda: mock_storage
    app.dependency_overrides[get_session_store] = lambda: SessionStore(redis, 100)
    app.dependency_overrides[get_login_limiter] = lambda: LoginLimiter(redis)
    with TestClient(app) as client:
        send_csrf_token(client)
        yield client
    app.dependency_overrides.clear()


def register(api, **changes):
    return api.post("/auth/register", json={**ACCOUNT, **changes})


def image_file():
    return {"file": ("a.png", io.BytesIO(b"x"), "image/png")}


def test_register_logs_in_and_never_stores_or_returns_the_password(api, db, redis):
    response = register(api)

    assert response.status_code == 201
    stored = db.query(User).one()
    assert response.json() == {"id": stored.id, "name": "Ana", "email": "ana@exemplo.com"}
    assert stored.password_hash.startswith("$argon2id$")
    assert len(redis.data) == 1
    assert api.cookies[SESSION_COOKIE] not in str(redis.data)
    assert api.get("/auth/me").json()["id"] == stored.id


def test_cookie_flags(api, monkeypatch):
    cookie = register(api).headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert f"max-age={settings.SESSION_TTL_SECONDS}" in cookie
    assert "secure" not in cookie

    monkeypatch.setattr(settings, "SESSION_COOKIE_SECURE", True)
    response = api.post("/auth/login", json=LOGIN)
    assert "secure" in response.headers["set-cookie"].lower()


def test_duplicate_email_gets_neutral_message(api, db):
    register(api)
    api.cookies.clear()

    response = register(api, email="ANA@exemplo.com ", name="Outra")

    assert response.status_code == 400
    assert response.json()["code"] == "REGISTRATION_FAILED"
    assert "já cadastrado" not in response.json()["detail"]
    assert "set-cookie" not in response.headers
    assert db.query(User).count() == 1


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"name": " "}, "INVALID_NAME"),
        ({"name": "a" * 81}, "INVALID_NAME"),
        ({"email": "sem-arroba"}, "INVALID_EMAIL"),
        ({"password": "curta"}, "INVALID_PASSWORD"),
        ({"password": "a" * 129}, "INVALID_PASSWORD"),
    ],
)
def test_register_validation(api, changes, code):
    response = register(api, **changes)

    assert response.status_code == 400
    assert response.json()["code"] == code


def test_wrong_password_and_unknown_email_answer_the_same(api):
    register(api)

    wrong = api.post("/auth/login", json={**LOGIN, "password": "senha-errada"})
    unknown = api.post("/auth/login", json={**LOGIN, "email": "ninguem@exemplo.com"})
    huge = api.post("/auth/login", json={**LOGIN, "password": "a" * 10_000})

    assert wrong.status_code == unknown.status_code == huge.status_code == 401
    assert wrong.json() == unknown.json() == huge.json()
    assert wrong.json()["detail"] == "E-mail ou senha incorretos."


def test_login_creates_a_new_session_and_drops_the_previous_one(api, redis):
    register(api)
    first = api.cookies[SESSION_COOKIE]

    assert api.post("/auth/login", json=LOGIN).status_code == 200

    assert api.cookies[SESSION_COOKIE] != first
    assert len(redis.data) == 1


def test_logout_kills_the_session_immediately(api, redis):
    register(api)
    token = api.cookies[SESSION_COOKIE]

    response = api.post("/auth/logout")

    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
    assert redis.data == {}
    api.cookies.clear()
    api.cookies.set(SESSION_COOKIE, token)
    assert api.get("/auth/me").status_code == 401
    assert api.post("/auth/logout").status_code == 204


def test_session_is_renewed_on_use_and_expires_when_idle(api, redis):
    register(api)

    redis.now = 90
    renewed = api.get("/auth/me")
    assert renewed.status_code == 200
    assert SESSION_COOKIE in renewed.headers["set-cookie"]

    redis.now = 180
    assert api.get("/auth/me").status_code == 200

    redis.now = 280
    expired = api.get("/auth/me")
    assert expired.status_code == 401
    assert expired.json()["detail"] == "Sua sessão expirou. Entre novamente."


@pytest.mark.parametrize(
    "method,url",
    [("get", "/images/"), ("get", "/images/1"), ("delete", "/images/1"), ("get", "/auth/me")],
)
def test_protected_routes_need_a_valid_session(api, method, url):
    assert api.request(method, url).status_code == 401

    api.cookies.set(SESSION_COOKIE, "token-inventado")
    assert api.request(method, url).status_code == 401


def test_upload_needs_session_and_images_are_isolated(api):
    assert api.post("/images/", files=image_file()).status_code == 401
    bearer = {"Authorization": "Bearer x"}
    assert api.post("/images/", headers=bearer, files=image_file()).status_code == 401

    ana = register(api).json()["id"]
    created = api.post("/images/", files=image_file())
    assert created.status_code == 201
    assert created.json()["user_id"] == ana

    register(api, email="bia@exemplo.com", name="Bia")
    assert api.get("/images/").json() == []
    assert api.get(f"/images/{created.json()['id']}").status_code == 404
    assert api.delete(f"/images/{created.json()['id']}").status_code == 404


def test_cors_allows_credentials_only_for_listed_origins(api):
    def preflight(origin):
        return api.options(
            "/auth/login",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        ).headers

    allowed = preflight(settings.CORS_ORIGINS[0])
    assert allowed["access-control-allow-origin"] == settings.CORS_ORIGINS[0]
    assert allowed["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in preflight("http://outro-site.com")


def test_wildcard_origin_is_rejected():
    with pytest.raises(ValueError):
        Settings(CORS_ORIGINS=["*"])


def test_old_env_file_with_clerk_variables_still_loads(tmp_path, required_env):
    env = tmp_path / ".env"
    env.write_text("CLERK_JWKS_URL=https://exemplo.invalid/jwks.json\n")

    Settings(_env_file=env)
