from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    PROJECT_NAME: str = "Gerenciador de Arquivos API"
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_SERVER: str = "db"
    POSTGRES_PORT: str = "5432"

    CLERK_JWKS_URL: str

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

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    # Chave do Clerk (deixaremos opcional por enquanto, até configurarmos a auth)
    CLERK_SECRET_KEY: str | None = None

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

settings = Settings()