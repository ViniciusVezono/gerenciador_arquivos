"""QA T06: o link só pode ir para o endereço da conta, tal como foi cadastrado.

O smtplib lê o destinatário como cabeçalho: `a<vitima@x>` e `(1)vitima@x` viram
`vitima@x`. Como cada variante é um e-mail diferente para o limite por e-mail, dava
para mandar quantos links se quisesse à mesma caixa.
"""
import smtplib
from contextlib import nullcontext

import pytest

from app.api.deps import get_user_repository_factory
from app.domain.user import password_reset
from app.core.security import get_password_reset_limiter, get_password_reset_store
from app.infrastructure.cache.login_limiter import LoginLimiter
from app.infrastructure.cache.password_reset_store import PasswordResetStore
from app.infrastructure.email import smtp as smtp_module
from app.infrastructure.persistence.repositories.user import SQLAlchemyUserRepository
from app.main import app
from tests.api.test_auth import api, redis  # noqa: F401  (fixtures)

VICTIM = "vitima@exemplo.test"


@pytest.fixture
def recipients(monkeypatch):
    """Endereços dos comandos RCPT TO, ou seja, para onde o e-mail vai de verdade."""
    sent = []

    class FakeSMTP(smtplib.SMTP):
        def __init__(self, *args, **kwargs):
            super().__init__()
            self.ehlo_resp = b"fake"
            self.does_esmtp = True

        def mail(self, sender, options=()):
            return 250, b"ok"

        def rcpt(self, recip, options=()):
            sent.append(smtplib.quoteaddr(recip)[1:-1])
            return 250, b"ok"

        def data(self, msg):
            return 250, b"ok"

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(smtp_module, "SMTP", FakeSMTP)
    return sent


@pytest.fixture
def client(api, db, redis):  # noqa: F811
    app.dependency_overrides[get_user_repository_factory] = lambda: (
        lambda: nullcontext(SQLAlchemyUserRepository(db))
    )
    app.dependency_overrides[get_password_reset_store] = lambda: PasswordResetStore(redis)
    app.dependency_overrides[get_password_reset_limiter] = lambda: LoginLimiter(
        redis, prefix="password_reset_requests"
    )
    return api


def register_and_ask_for_link(client, email):
    created = client.post(
        "/auth/register",
        json={"name": "QA", "email": email, "password": "senha-ficticia-QA"},
    )
    response = client.post("/auth/forgot-password", json={"email": email})
    return created, response


def test_link_goes_to_the_address_of_the_account(client, recipients):
    created, response = register_and_ask_for_link(client, VICTIM)
    assert created.status_code == 201
    assert response.status_code == 202
    assert recipients == [VICTIM]


@pytest.mark.parametrize(
    "email", [f"<{VICTIM}>", f"a<{VICTIM}>", f"(1){VICTIM}"], ids=["colchetes", "nome", "comentario"]
)
def test_link_never_goes_to_an_address_other_than_the_account_one(client, recipients, email):
    # Serve para as duas correções possíveis: recusar o formato ou não enviar
    register_and_ask_for_link(client, email)
    assert set(recipients) <= {email}


def test_used_link_does_not_clear_the_login_limit(client, redis, monkeypatch):  # noqa: F811
    links = []
    monkeypatch.setattr(
        password_reset, "send_password_reset_email", lambda to, link: links.append(link)
    )
    register_and_ask_for_link(client, VICTIM)
    body = {"token": links[0].split("token=")[1], "password": "outra-ficticia-QA"}
    assert client.post("/auth/reset-password", json=body).status_code == 204

    email_key, _ = LoginLimiter._keys(VICTIM, "")
    redis.set(email_key, 5, ex=900)

    assert client.post("/auth/reset-password", json=body).status_code == 400
    assert redis.get(email_key) == "5"
