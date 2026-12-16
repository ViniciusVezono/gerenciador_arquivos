"""T03: guardas da limpeza irreversível (somente dublês e SQLite em memória)."""
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError
from sqlalchemy import create_engine, text

from app.core.config import settings
from app.infrastructure.persistence import database
from app.scripts import limpar_dados_antigos as script


@pytest.fixture
def engine():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE images (id INTEGER)"))
        connection.execute(text("INSERT INTO images VALUES (1)"))
    return engine


def _images(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM images")).scalar()


def _s3(pages):
    client = MagicMock()
    client.get_paginator.return_value.paginate.return_value = pages
    return client


def _client_error(code):
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "ListObjectsV2")


def test_deletes_every_page_and_only_lists_the_app_prefix(engine):
    s3 = _s3([{"Contents": [{"Key": "usuarios/a"}]}, {"Contents": [{"Key": "usuarios/b"}]}])

    assert script.cleanup(engine, s3, "bucket", confirm=True) == (1, 2)

    s3.get_paginator.return_value.paginate.assert_called_once_with(Bucket="bucket", Prefix="usuarios/")
    assert [call.kwargs["Key"] for call in s3.delete_object.call_args_list] == ["usuarios/a", "usuarios/b"]


def test_missing_bucket_counts_zero_objects(engine):
    s3 = MagicMock()
    s3.get_paginator.return_value.paginate.side_effect = _client_error("NoSuchBucket")

    assert script.cleanup(engine, s3, "bucket", confirm=False) == (1, 0)


def test_other_listing_error_deletes_nothing(engine):
    s3 = MagicMock()
    s3.get_paginator.return_value.paginate.side_effect = _client_error("AccessDenied")

    with pytest.raises(ClientError):
        script.cleanup(engine, s3, "bucket", confirm=True)
    assert _images(engine) == 1


def test_storage_delete_failure_keeps_rows_for_retry(engine):
    s3 = _s3([{"Contents": [{"Key": "usuarios/a"}]}])
    s3.delete_object.side_effect = _client_error("InternalError")

    with pytest.raises(ClientError):
        script.cleanup(engine, s3, "bucket", confirm=True)
    assert _images(engine) == 1


@pytest.mark.parametrize(
    "name, value",
    [("AWS_ENDPOINT_URL", "https://s3.exemplo.invalid"), ("POSTGRES_SERVER", "banco.exemplo.invalid")],
)
def test_command_refuses_remote_target_before_connecting(monkeypatch, capsys, name, value):
    monkeypatch.setattr(settings, "AWS_ENDPOINT_URL", "http://ministack:4566")
    monkeypatch.setattr(settings, "POSTGRES_SERVER", "db")
    monkeypatch.setattr(settings, name, value)
    client = MagicMock()
    monkeypatch.setattr(script.boto3, "client", client)
    monkeypatch.setattr("sys.argv", ["limpar", "--confirmar"])

    assert script.main() == 1

    client.assert_not_called()
    assert "Limpeza recusada" in capsys.readouterr().err


def test_command_without_flag_only_counts(monkeypatch, capsys):
    monkeypatch.setattr(settings, "AWS_ENDPOINT_URL", "http://ministack:4566")
    monkeypatch.setattr(settings, "POSTGRES_SERVER", "db")
    monkeypatch.setattr(script.boto3, "client", MagicMock())
    cleanup = MagicMock(return_value=(2, 3))
    monkeypatch.setattr(script, "cleanup", cleanup)
    monkeypatch.setattr("sys.argv", ["limpar"])

    assert script.main() == 0

    assert cleanup.call_args.args[3] is False
    assert "Nada foi alterado" in capsys.readouterr().out


def test_missing_bucket_dry_run_warns_and_keeps_rows(engine, capsys):
    s3 = MagicMock()
    s3.get_paginator.return_value.paginate.side_effect = _client_error("NoSuchBucket")

    assert script.cleanup(engine, s3, "nome-errado", confirm=False) == (1, 0)

    assert _images(engine) == 1
    s3.delete_object.assert_not_called()
    assert "não existe" in capsys.readouterr().err


@pytest.mark.parametrize(
    "flags, confirm, allow_missing",
    [(["--sem-bucket"], False, True), (["--confirmar"], True, False), (["--confirmar", "--sem-bucket"], True, True)],
)
def test_command_passes_flags_and_shows_target_without_password(
    monkeypatch, capsys, flags, confirm, allow_missing
):
    monkeypatch.setattr(settings, "AWS_ENDPOINT_URL", "http://ministack:4566")
    monkeypatch.setattr(settings, "POSTGRES_SERVER", "db")
    engine = MagicMock()
    engine.url.host, engine.url.database, engine.url.password = "db", "banco_qa", "senha-ficticia-qa"
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(script.boto3, "client", MagicMock())
    cleanup = MagicMock(return_value=(0, 0))
    monkeypatch.setattr(script, "cleanup", cleanup)
    monkeypatch.setattr("sys.argv", ["limpar", *flags])

    assert script.main() == 0

    assert cleanup.call_args.args[3:] == (confirm, allow_missing)
    out = capsys.readouterr().out
    assert "Alvo: banco db/banco_qa" in out
    assert "senha-ficticia-qa" not in out
