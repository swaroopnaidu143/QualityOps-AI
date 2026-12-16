"""Typed settings loaded from the project-root .env file."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        repr=False,
    )

    app_name: str = Field("QualityOps AI", alias="APP_NAME")
    app_version: str = Field("0.1.0", alias="APP_VERSION")
    app_env: str = Field("development", alias="APP_ENV")
    api_prefix: str = Field("/api/v1", alias="API_PREFIX")
    backend_host: str = Field("127.0.0.1", alias="BACKEND_HOST")
    backend_port: int = Field(8100, ge=1, le=65535, alias="BACKEND_PORT")
    frontend_port: int = Field(5174, ge=1, le=65535, alias="FRONTEND_PORT")
    postgres_host: str = Field("127.0.0.1", alias="POSTGRES_HOST")
    postgres_port: int = Field(5433, ge=1, le=65535, alias="POSTGRES_PORT")
    postgres_db: str = Field("qualityops_ai", alias="POSTGRES_DB")
    postgres_user: str = Field("qualityops_user", alias="POSTGRES_USER")
    postgres_password: SecretStr = Field(SecretStr(""), alias="POSTGRES_PASSWORD")
    redis_host: str = Field("127.0.0.1", alias="REDIS_HOST")
    redis_port: int = Field(6380, ge=1, le=65535, alias="REDIS_PORT")
    redis_password: SecretStr = Field(SecretStr(""), alias="REDIS_PASSWORD")
    jwt_secret_key: SecretStr = Field(SecretStr(""), alias="JWT_SECRET_KEY")
    compose_project_name: str = Field("qualityopsai", alias="COMPOSE_PROJECT_NAME")
    demo_enabled: bool = Field(False, alias="DEMO_ENABLED")
    demo_allow_execution: bool = Field(False, alias="DEMO_ALLOW_EXECUTION")
    ai_enabled: bool = Field(False, alias="AI_ENABLED")
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    @field_validator("app_env")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("api_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        prefix = "/" + value.strip().strip("/")
        if prefix == "/":
            raise ValueError("API_PREFIX cannot be empty")
        return prefix

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def redis_url(self) -> str:
        password = self.redis_password.get_secret_value()
        auth = f":{quote(password, safe='')}@" if password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/0"

    @property
    def cors_origins(self) -> list[str]:
        return [f"http://localhost:{self.frontend_port}", f"http://127.0.0.1:{self.frontend_port}"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
