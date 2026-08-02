from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-5.5-mini"
    openai_timeout_seconds: float = 20.0
    database_url: SecretStr = SecretStr("sqlite:///./data/goals.db")
    log_level: str = "INFO"
    ai_rate_limit_requests: int = Field(default=10, gt=0)
    ai_rate_limit_window_seconds: int = Field(default=60, gt=0)
    ai_rate_limit_max_clients: int = Field(default=10_000, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
