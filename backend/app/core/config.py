from typing import List
from urllib.parse import urlsplit
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Gerenciador de Arquivos API"
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_SERVER: str = "db"
    POSTGRES_PORT: str = "5432"

    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    AWS_REGION: str 
    AWS_ENDPOINT_URL: str
    # Endereço do S3 visto pelo navegador, usado nas presigned URLs.
    # Sem valor, usa AWS_ENDPOINT_URL.
    AWS_PUBLIC_ENDPOINT_URL: str | None = None
    S3_BUCKET_NAME: str
    
    # Redis (sessões) e servidor SMTP (Mailpit no ambiente local)
    REDIS_URL: str = "redis://redis:6379/0"
    SMTP_HOST: str = "mailpit"
    SMTP_PORT: int = 1025
    SMTP_FROM: str = "nao-responda@gerenciador.local"
    # Endereço do frontend usado nos links enviados por e-mail. Vem só daqui, nunca
    # do header Host da requisição.
    FRONTEND_URL: str = "http://localhost:3000"

    # Sessão: validade renovada a cada uso (padrão: 7 dias)
    SESSION_TTL_SECONDS: int = 7 * 24 * 60 * 60
    # True quando a aplicação for servida por HTTPS
    SESSION_COOKIE_SECURE: bool = False

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _explicit_origins(cls, origins: List[str]) -> List[str]:
        # O cookie de sessão viaja com credentials: "*" liberaria qualquer site
        if "*" in origins:
            raise ValueError("CORS_ORIGINS precisa listar as origens, sem '*'.")
        return origins

    @field_validator("FRONTEND_URL")
    @classmethod
    def _absolute_frontend_url(cls, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.query or parts.fragment:
            raise ValueError("FRONTEND_URL precisa ser uma URL http(s), sem query nem fragmento.")
        return url.rstrip("/")

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    # extra="ignore": um .env antigo, ainda com variáveis do Clerk, não derruba a API
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

settings = Settings()