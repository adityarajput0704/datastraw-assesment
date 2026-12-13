from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    database_url: str = Field(default="sqlite:///./roster.db", alias="DATABASE_URL")
    cors_origins: str = Field(
        default="*",
        alias="CORS_ORIGINS",
    )
    solver_time_limit_seconds: int = Field(default=20, alias="SOLVER_TIME_LIMIT_SECONDS")
    solver_workers: int = Field(default=1, alias="SOLVER_WORKERS")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    seed_on_startup: bool = Field(default=False, alias="SEED_ON_STARTUP")
    static_dir: str = Field(default="/app/static", alias="STATIC_DIR")
    timezone: str = Field(default="Asia/Kolkata", alias="TZ")
    port: int = Field(default=8000, alias="PORT")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
