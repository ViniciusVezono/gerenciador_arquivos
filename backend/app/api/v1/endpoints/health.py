from fastapi import APIRouter, Depends
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.api.deps import get_db
from app.infrastructure.cache.redis import create_redis_client
from app.infrastructure.email.smtp import check_smtp_connection

router = APIRouter()

def _check_redis() -> str:
    try:
        with create_redis_client() as client:
            client.ping()
        return "ok"
    except Exception as e:
        logger.warning(f"Redis indisponível: {e}")
        return "error"


def _check_email() -> str:
    try:
        check_smtp_connection()
        return "ok"
    except Exception as e:
        logger.warning(f"SMTP indisponível: {e}")
        return "error"


@router.get("/")
def health_check(db: Session = Depends(get_db)):
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "ok",
        "message": "API rodando",
        "database": db_status,
        "redis": _check_redis(),
        "email": _check_email()
    }
