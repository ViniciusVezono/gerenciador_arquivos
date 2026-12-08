from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import create_engine, text

from app.core.config import settings
from app.infrastructure.persistence import database
from app.scripts import limpar_dados_antigos as script
from app.scripts.limpar_dados_antigos import CleanupRefused, cleanup, ensure_local


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE images (id INTEGER)"))
        connection.execute(text("INSERT INTO images VALUES (1), (2)"))
    return engine


@pytest.fixture
def s3():
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": "usuarios/a/1.png"}]}
    ]
    return client


def _images(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM images")).scalar()


def test_without_confirmation_nothing_is_deleted(engine, s3):
    assert cleanup(engine, s3, "bucket", confirm=False) == (2, 1)
    assert _images(engine) == 2
    s3.delete_object.assert_not_called()


def test_confirmation_deletes_rows_and_objects(engine, s3):
    assert cleanup(engine, s3, "bucket", confirm=True) == (2, 1)
    assert _images(engine) == 0
    s3.delete_object.assert_called_once_with(Bucket="bucket", Key="usuarios/a/1.png")


def test_refuses_when_new_users_exist(engine, s3):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id TEXT)"))
        connection.execute(text("INSERT INTO users VALUES ('u1')"))

    with pytest.raises(CleanupRefused):
        cleanup(engine, s3, "bucket", confirm=True)
    assert _images(engine) == 2
    s3.delete_object.assert_not_called()


def test_missing_bucket_with_images_is_refused_unless_allowed(engine, s3):
    s3.get_paginator.return_value.paginate.side_effect = ClientError(
        {"Error": {"Code": "NoSuchBucket"}}, "ListObjectsV2"
    )

    with pytest.raises(CleanupRefused):
        cleanup(engine, s3, "nome-errado", confirm=True)
    assert _images(engine) == 2

    assert cleanup(engine, s3, "nome-errado", confirm=True, allow_missing_bucket=True) == (2, 0)
    assert _images(engine) == 0


@pytest.mark.parametrize("flag", ["--c", "--conf", "--confirma", "--sem"])
def test_abbreviated_flags_are_rejected(monkeypatch, flag):
    run = MagicMock()
    monkeypatch.setattr(script, "cleanup", run)
    monkeypatch.setattr("sys.argv", ["limpar", flag])

    with pytest.raises(SystemExit) as error:
        script.main()

    assert error.value.code == 2
    run.assert_not_called()


def test_refuses_when_the_real_connection_is_remote(monkeypatch):
    monkeypatch.setattr(settings, "AWS_ENDPOINT_URL", "http://ministack:4566")
    monkeypatch.setattr(settings, "POSTGRES_SERVER", "db")
    remote = MagicMock()
    remote.url.host = "banco.exemplo.invalid"
    monkeypatch.setattr(database, "engine", remote)
    client = MagicMock()
    monkeypatch.setattr(script.boto3, "client", client)
    monkeypatch.setattr("sys.argv", ["limpar", "--confirmar"])

    assert script.main() == 1
    client.assert_not_called()


@pytest.mark.parametrize(
    "endpoint, db_host",
    [
        (None, "db"),
        ("", "db"),
        ("https://s3.us-east-1.amazonaws.com", "db"),
        ("http://localhost.example.com:4566", "db"),
        ("http://ministack:4566", "banco.exemplo.com"),
    ],
)
def test_refuses_remote_targets(endpoint, db_host):
    with pytest.raises(CleanupRefused):
        ensure_local(endpoint, db_host)


def test_accepts_local_targets():
    ensure_local("http://ministack:4566", "db")
    ensure_local("http://localhost:4566", "localhost")
