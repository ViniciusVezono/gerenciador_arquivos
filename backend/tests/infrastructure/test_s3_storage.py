import pytest

from app.core.config import settings
from app.infrastructure.storage.s3 import S3StorageClient


@pytest.fixture
def storage_settings(monkeypatch):
    monkeypatch.setattr(S3StorageClient, "_ensure_bucket_exists", lambda self: None)
    monkeypatch.setattr(settings, "AWS_ENDPOINT_URL", "http://s3-interno:4566")
    monkeypatch.setattr(settings, "S3_BUCKET_NAME", "bucket-teste")
    return monkeypatch


def test_presigned_url_uses_public_endpoint(storage_settings):
    storage_settings.setattr(settings, "AWS_PUBLIC_ENDPOINT_URL", "http://s3-publico:9000")

    storage = S3StorageClient()
    url = storage.generate_presigned_url("usuarios/u/foto.png")

    assert url.startswith("http://s3-publico:9000/bucket-teste/usuarios/u/foto.png?")
    assert storage.client.meta.endpoint_url == "http://s3-interno:4566"


def test_presigned_url_falls_back_to_internal_endpoint(storage_settings):
    storage_settings.setattr(settings, "AWS_PUBLIC_ENDPOINT_URL", None)

    url = S3StorageClient().generate_presigned_url("foto.png")

    assert url.startswith("http://s3-interno:4566/bucket-teste/foto.png?")
