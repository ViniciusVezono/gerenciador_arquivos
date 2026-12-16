import traceback

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

class AppException(Exception):
    def __init__(
        self,
        message: str,
        code: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        headers: dict[str, str] | None = None,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.headers = headers

class StorageException(AppException):
    def __init__(self, message: str = "Storage operation failed", code: str = "STORAGE_ERROR"):
        super().__init__(message=message, code=code, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

class NotFoundException(AppException):
    def __init__(self, message: str = "Resource not found", code: str = "NOT_FOUND"):
        super().__init__(message=message, code=code, status_code=status.HTTP_404_NOT_FOUND)

class UnauthorizedException(AppException):
    def __init__(self, message: str = "Unauthorized access", code: str = "UNAUTHORIZED"):
        super().__init__(message=message, code=code, status_code=status.HTTP_401_UNAUTHORIZED)


async def app_exception_handler(request: Request, exc: AppException):
    logger.error(f"AppException: {exc.code} - {exc.message}")
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
        headers=exc.headers,
    )

async def general_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled exception: {str(exc)}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error", "code": "INTERNAL_SERVER_ERROR"},
    )


async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    # Sem a mensagem da exceção nem a cadeia de causas: o Postgres põe valores nelas
    # (ex.: "DETAIL: Failing row contains (...)", com e-mail e hash), mesmo com
    # hide_parameters. Ficam o tipo, o SQLSTATE e os locais do código.
    orig = getattr(exc, "orig", None)
    # psycopg 3 expõe `sqlstate`; psycopg2, `pgcode`
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    frames = "".join(traceback.format_tb(exc.__traceback__))
    logger.error(
        f"Erro de banco em {request.method} {request.url.path}: {type(exc).__name__} "
        f"(causa={type(orig).__name__}, sqlstate={sqlstate})\n{frames}"
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error", "code": "INTERNAL_SERVER_ERROR"},
    )


async def redis_exception_handler(request: Request, exc: RedisError):
    logger.error(f"Redis indisponível em {request.method} {request.url.path}: {type(exc).__name__}")
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "detail": "Serviço indisponível no momento. Tente de novo em instantes.",
            "code": "SERVICE_UNAVAILABLE",
        },
    )


_VALIDATION_MESSAGES = {
    "missing": "Campo obrigatório.",
    "string_type": "Deve ser um texto.",
    "string_unicode": "Contém caracteres não permitidos.",
    "invalid_characters": "Contém caracteres não permitidos.",
    "int_parsing": "Deve ser um número inteiro.",
    "int_type": "Deve ser um número inteiro.",
    "int_from_float": "Deve ser um número inteiro.",
    "json_invalid": "O corpo da requisição não é um JSON válido.",
    "model_attributes_type": "O corpo da requisição deve ser um objeto JSON.",
}


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Só o nome do campo e um texto nosso: `input`, `ctx` e `msg` do Pydantic
    # podem trazer o valor enviado, inclusive a senha.
    errors = []
    for error in exc.errors():
        loc = error.get("loc", ())
        kind = error.get("type")
        field = "corpo" if kind == "json_invalid" or len(loc) < 2 else str(loc[-1])
        errors.append(
            {"campo": field, "mensagem": _VALIDATION_MESSAGES.get(kind, "Valor inválido.")}
        )
    detail = " ".join(
        e["mensagem"] if e["campo"] == "corpo" else f"{e['campo']}: {e['mensagem']}"
        for e in errors
    )
    return JSONResponse(
        status_code=422,
        content={"detail": detail, "code": "VALIDATION_ERROR", "errors": errors},
    )
