"""QA T05: variações de token CSRF inválido e corrida no contador de tentativas por IP."""
import pytest

from app.core.csrf import CSRF_HEADER, csrf_token_for
from app.core.security import SESSION_COOKIE
from app.infrastructure.cache.login_limiter import MAX_ATTEMPTS, LoginLimiter
from tests.api.test_auth import FakeRedis, api, image_file, redis, register  # noqa: F401


@pytest.mark.parametrize(
    "make",
    [
        lambda token, session: token.upper(),
        lambda token, session: token[:-1],
        lambda token, session: token + "a",
        lambda token, session: session,
        lambda token, session: "\xe9\xff".encode("latin-1"),
    ],
    ids=["maiusculo", "truncado", "com-sufixo", "token-de-sessao", "nao-ascii"],
)
def test_almost_valid_tokens_are_403(api, make):
    assert register(api).status_code == 201
    api.event_hooks["request"].clear()
    session = api.cookies[SESSION_COOKIE]

    response = api.post(
        "/images/",
        files=image_file(),
        headers={CSRF_HEADER: make(csrf_token_for(session), session)},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "CSRF_INVALID"


def test_token_in_query_string_is_not_accepted(api):
    assert register(api).status_code == 201
    api.event_hooks["request"].clear()
    token = csrf_token_for(api.cookies[SESSION_COOKIE])

    response = api.post("/images/", params={"csrf_token": token}, files=image_file())

    assert response.status_code == 403


@pytest.mark.xfail(
    strict=True,
    reason="T05: succeeded() faz DECR e DEL em idas separadas ao Redis; o DEL apaga "
    "falhas do IP que entram no meio. Remover este marcador junto com a correção.",
)
def test_failures_arriving_while_a_success_is_settled_still_count(monkeypatch):
    fake = FakeRedis()
    limiter = LoginLimiter(fake)
    ip = "203.0.113.7"
    pending = [f"alvo{n}@exemplo.test" for n in range(MAX_ATTEMPTS)]

    def concurrent_failures():
        while pending:
            assert limiter.hit(pending.pop(), ip) == 0

    real_delete = fake.delete
    ip_key = LoginLimiter._keys("x", ip)[1]

    def delete(*keys):
        if ip_key in keys:
            concurrent_failures()
        return real_delete(*keys)

    assert limiter.hit("propria@exemplo.test", ip) == 0
    monkeypatch.setattr(fake, "delete", delete)
    limiter.succeeded("propria@exemplo.test", ip)
    concurrent_failures()  # implementação atômica: elas chegam logo depois

    assert limiter.hit("mais-um@exemplo.test", ip) > 0
