from unittest.mock import MagicMock

from app.api.v1.endpoints import health
from app.core.config import settings
from app.infrastructure.cache.redis import create_redis_client
from app.infrastructure.email import smtp


def test_health_reports_redis_and_email_ok(client, monkeypatch):
    monkeypatch.setattr(health, "create_redis_client", MagicMock())
    monkeypatch.setattr(health, "check_smtp_connection", MagicMock())

    body = client.get("/health/").json()

    assert body["redis"] == "ok"
    assert body["email"] == "ok"


def test_health_reports_failures_without_details(client, monkeypatch):
    failure = MagicMock(side_effect=ConnectionError("host interno"))
    monkeypatch.setattr(health, "create_redis_client", failure)
    monkeypatch.setattr(health, "check_smtp_connection", failure)

    response = client.get("/health/")

    assert response.status_code == 200
    assert response.json()["redis"] == "error"
    assert response.json()["email"] == "error"
    assert "host interno" not in response.text


def test_redis_client_uses_env_url(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", "redis://outro-host:6380/2")

    kwargs = create_redis_client().connection_pool.connection_kwargs

    assert (kwargs["host"], kwargs["port"], kwargs["db"]) == ("outro-host", 6380, 2)


def test_smtp_check_uses_env_host_and_port(monkeypatch):
    server = MagicMock()
    server.return_value.__enter__.return_value.noop.return_value = (250, b"OK")
    monkeypatch.setattr(smtp, "SMTP", server)
    monkeypatch.setattr(settings, "SMTP_HOST", "outro-smtp")
    monkeypatch.setattr(settings, "SMTP_PORT", 2525)

    smtp.check_smtp_connection()

    server.assert_called_once_with("outro-smtp", 2525, timeout=2)
