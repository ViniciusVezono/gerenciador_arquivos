"""Critérios de aceite da T04 que test_auth.py não cobria diretamente."""
import pytest

from app.core.security import SESSION_COOKIE
from tests.api.test_auth import LOGIN, api, image_file, redis, register  # noqa: F401


def test_registration_has_no_attempt_limit(api):  # noqa: F811
    assert register(api).status_code == 201

    for _ in range(12):
        response = register(api)
        assert response.status_code == 400
        assert response.json()["code"] == "REGISTRATION_FAILED"


def test_logout_keeps_the_other_sessions_of_the_same_user(api, redis):  # noqa: F811
    register(api)
    first = api.cookies[SESSION_COOKIE]
    api.cookies.clear()
    assert api.post("/auth/login", json=LOGIN).status_code == 200
    assert len(redis.data) == 2

    assert api.post("/auth/logout").status_code == 204

    api.cookies.clear()
    api.cookies.set(SESSION_COOKIE, first)
    assert api.get("/auth/me").status_code == 200


def test_register_does_not_reuse_a_planted_token(api):  # noqa: F811
    api.cookies.set(SESSION_COOKIE, "token-plantado")

    response = register(api)

    assert response.status_code == 201
    assert "token-plantado" not in response.headers["set-cookie"]


def test_expired_session_is_refused_on_every_image_route(api, redis):  # noqa: F811
    register(api)
    redis.now = 101

    responses = [
        api.get("/images/"),
        api.get("/images/1"),
        api.delete("/images/1"),
        api.post("/images/", files=image_file()),
    ]

    assert [r.status_code for r in responses] == [401] * 4
    assert {r.json()["code"] for r in responses} == {"SESSION_INVALID"}


@pytest.mark.parametrize(
    "method,url,field",
    [
        ("get", "/images/?skip=valor-privado", "skip"),
        ("get", "/images/valor-privado", "image_id"),
        ("delete", "/images/valor-privado", "image_id"),
    ],
)
def test_422_on_image_routes_does_not_echo_the_value(api, method, url, field):  # noqa: F811
    register(api)

    response = api.request(method, url)

    assert response.status_code == 422
    assert response.json()["detail"] == f"{field}: Deve ser um número inteiro."
    assert "valor-privado" not in response.text
