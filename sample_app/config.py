"""QualityShop configuration kept separate from QualityOps credentials."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]


class ShopSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", case_sensitive=False)
    db_host: str = Field("127.0.0.1", alias="QUALITYSHOP_POSTGRES_HOST")
    db_port: int = Field(5434, alias="QUALITYSHOP_POSTGRES_PORT")
    db_name: str = Field("qualityshop", alias="QUALITYSHOP_POSTGRES_DB")
    db_user: str = Field("qualityshop_user", alias="QUALITYSHOP_POSTGRES_USER")
    db_password: SecretStr = Field(SecretStr(""), alias="QUALITYSHOP_POSTGRES_PASSWORD")
    session_minutes: int = Field(240, alias="QUALITYSHOP_SESSION_MINUTES")
    defect_demo: bool = Field(False, alias="QUALITYSHOP_DEFECT_DEMO")
    environment: str = Field("development", alias="QUALITYSHOP_ENV")

    @property
    def database_url(self) -> URL:
        if not self.db_password.get_secret_value():
            raise ValueError("QualityShop database secret is not configured")
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )


@lru_cache(maxsize=1)
def get_settings() -> ShopSettings:
    return ShopSettings()
