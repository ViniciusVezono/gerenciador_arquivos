"""Apaga os dados da época do Clerk, só no ambiente local.

Sem argumentos, apenas conta o que seria apagado:
    python -m app.scripts.limpar_dados_antigos
Para apagar de verdade (irreversível):
    python -m app.scripts.limpar_dados_antigos --confirmar
"""
import argparse
import sys
from urllib.parse import urlparse

import boto3
from botocore.exceptions import ClientError
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.core.config import settings

LOCAL_S3_HOSTS = {"ministack", "localhost", "127.0.0.1"}
LOCAL_DB_HOSTS = {"db", "localhost", "127.0.0.1"}
# Único prefixo em que o app grava arquivos
PREFIX = "usuarios/"


class CleanupRefused(Exception):
    pass


def ensure_local(s3_endpoint_url: str | None, db_host: str) -> None:
    host = urlparse(s3_endpoint_url or "").hostname
    if host not in LOCAL_S3_HOSTS:
        raise CleanupRefused("AWS_ENDPOINT_URL não é um storage local.")
    if db_host not in LOCAL_DB_HOSTS:
        raise CleanupRefused("POSTGRES_SERVER não é um banco local.")


def _count(engine: Engine, table: str) -> int:
    if not inspect(engine).has_table(table):
        return 0
    with engine.connect() as connection:
        return connection.execute(text(f"SELECT count(*) FROM {table}")).scalar()


def _list_keys(s3, bucket: str) -> list[str]:
    keys: list[str] = []
    try:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
            keys.extend(item["Key"] for item in page.get("Contents", []))
    except ClientError as e:
        if e.response["Error"]["Code"] != "NoSuchBucket":
            raise
    return keys


def cleanup(engine: Engine, s3, bucket: str, confirm: bool) -> tuple[int, int]:
    """Devolve (linhas de images, objetos do bucket) encontrados ou apagados."""
    if _count(engine, "users"):
        raise CleanupRefused(
            "Já existem usuários novos; os arquivos atuais não são dados antigos."
        )

    images = _count(engine, "images")
    keys = _list_keys(s3, bucket)

    if confirm:
        # Storage primeiro: se falhar, as linhas continuam e dá para repetir
        for key in keys:
            s3.delete_object(Bucket=bucket, Key=key)
        if images:
            with engine.begin() as connection:
                connection.execute(text("DELETE FROM images"))

    return images, len(keys)


def main() -> int:
    parser = argparse.ArgumentParser(description="Apaga os dados antigos (só local).")
    parser.add_argument("--confirmar", action="store_true", help="apaga de verdade")
    args = parser.parse_args()

    try:
        ensure_local(settings.AWS_ENDPOINT_URL, settings.POSTGRES_SERVER)

        from app.infrastructure.persistence.database import engine

        s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
            endpoint_url=settings.AWS_ENDPOINT_URL,
        )
        images, objects = cleanup(engine, s3, settings.S3_BUCKET_NAME, args.confirmar)
    except CleanupRefused as e:
        print(f"Limpeza recusada: {e}", file=sys.stderr)
        return 1

    verb = "Apagados" if args.confirmar else "Seriam apagados"
    print(f"{verb}: {images} registro(s) de imagem e {objects} arquivo(s) em {PREFIX}")
    if not args.confirmar:
        print("Nada foi alterado. Use --confirmar para apagar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
