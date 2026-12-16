"""T02: Redis e Mailpit configurados por variáveis de ambiente."""
import socket
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings, settings
from app.infrastructure.email import smtp

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"
NEW_VARS = ("REDIS_URL", "SMTP_HOST", "SMTP_PORT")


def _env_example() -> dict:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_env_example_matches_code_defaults():
    example = _env_example()

    for name in NEW_VARS:
        assert example[name] == str(Settings.model_fields[name].default)


def test_old_env_without_new_vars_uses_docker_defaults(monkeypatch, required_env):
    for name in NEW_VARS:
        monkeypatch.delenv(name, raising=False)

    loaded = Settings(_env_file=None)

    assert (loaded.REDIS_URL, loaded.SMTP_HOST, loaded.SMTP_PORT) == ("redis://redis:6379/0", "mailpit", 1025)


def test_environment_overrides_defaults(monkeypatch, required_env):
    monkeypatch.setenv("REDIS_URL", "redis://qa-redis:6390/3")
    monkeypatch.setenv("SMTP_HOST", "qa-smtp")
    monkeypatch.setenv("SMTP_PORT", "2525")

    loaded = Settings(_env_file=None)

    assert (loaded.REDIS_URL, loaded.SMTP_HOST, loaded.SMTP_PORT) == ("redis://qa-redis:6390/3", "qa-smtp", 2525)


@pytest.mark.parametrize("redis_url", ["redis://127.0.0.1:{port}/0", "nao-e-url"])
def test_health_with_real_clients_and_unreachable_services(client, monkeypatch, redis_url):
    port = _closed_port()
    monkeypatch.setattr(settings, "REDIS_URL", redis_url.format(port=port))
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", port)

    response = client.get("/health/")

    assert response.status_code == 200
    assert (response.json()["redis"], response.json()["email"]) == ("error", "error")
    assert "127.0.0.1" not in response.text


def test_smtp_check_rejects_unexpected_reply(monkeypatch):
    server = MagicMock()
    server.return_value.__enter__.return_value.noop.return_value = (421, b"indisponivel")
    monkeypatch.setattr(smtp, "SMTP", server)

    with pytest.raises(ConnectionError):
        smtp.check_smtp_connection()
