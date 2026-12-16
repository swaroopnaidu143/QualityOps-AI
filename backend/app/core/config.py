"""Typed application settings loaded from the project-root environment file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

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
    jwt_issuer: str = Field("qualityops-ai", alias="JWT_ISSUER")
    jwt_audience: str = Field("qualityops-ai-api", alias="JWT_AUDIENCE")
    access_token_minutes: int = Field(15, ge=5, le=60, alias="ACCESS_TOKEN_MINUTES")
    refresh_session_days: int = Field(7, ge=1, le=30, alias="REFRESH_SESSION_DAYS")
    demo_session_minutes: int = Field(20, ge=5, le=60, alias="DEMO_SESSION_MINUTES")
    auth_cookie_name: str = Field("qualityops_refresh", alias="AUTH_COOKIE_NAME")
    auth_cookie_secure: bool = Field(False, alias="AUTH_COOKIE_SECURE")
    demo_enabled: bool = Field(False, alias="DEMO_ENABLED")
    demo_allow_execution: bool = Field(False, alias="DEMO_ALLOW_EXECUTION")
    demo_project_slug: str = Field("demo-ecommerce", alias="DEMO_PROJECT_SLUG")
    login_rate_limit: int = Field(5, ge=1, le=100, alias="LOGIN_RATE_LIMIT")
    refresh_rate_limit: int = Field(10, ge=1, le=200, alias="REFRESH_RATE_LIMIT")
    demo_rate_limit: int = Field(5, ge=1, le=100, alias="DEMO_RATE_LIMIT")
    admin_rate_limit: int = Field(30, ge=1, le=500, alias="ADMIN_RATE_LIMIT")
    rate_limit_window_seconds: int = Field(60, ge=10, le=3600, alias="RATE_LIMIT_WINDOW_SECONDS")
    compose_project_name: str = Field("qualityopsai", alias="COMPOSE_PROJECT_NAME")
    ai_enabled: bool = Field(False, alias="AI_ENABLED")
    ai_provider: Literal["offline", "openai", "gemini"] = Field("offline", alias="AI_PROVIDER")
    ai_model: str = Field("gpt-4o-mini", min_length=1, max_length=100, alias="AI_MODEL")
    ai_api_key: SecretStr = Field(SecretStr(""), alias="AI_API_KEY")
    ai_timeout_seconds: float = Field(10, ge=2, le=20, alias="AI_TIMEOUT_SECONDS")
    public_origin: str = Field("", alias="PUBLIC_ORIGIN")
    monitoring_target: Literal["off", "host", "compose"] = Field("off", alias="MONITORING_TARGET")
    worker_execution_enabled: bool = Field(True, alias="WORKER_EXECUTION_ENABLED")

    @field_validator("public_origin")
    @classmethod
    def validate_public_origin(cls, value: str) -> str:
        if not value:
            return ""
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("PUBLIC_ORIGIN must be an exact HTTPS origin")
        return value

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
    def cookie_secure(self) -> bool:
        return self.auth_cookie_secure or self.app_env != "development"

    @property
    def cors_origins(self) -> list[str]:
        if self.app_env != "development":
            return [self.public_origin] if self.public_origin else []
        return [f"http://localhost:{self.frontend_port}", f"http://127.0.0.1:{self.frontend_port}"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
