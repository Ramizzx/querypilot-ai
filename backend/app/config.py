import os
from datetime import date
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ProviderName = Literal["openai", "anthropic", "google"]


class ModelConfig(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    provider: ProviderName
    model: str = Field(min_length=1, max_length=120)
    input_usd_per_million: float | None = Field(default=None, gt=0)
    output_usd_per_million: float | None = Field(default=None, gt=0)

    @property
    def priced(self) -> bool:
        return self.input_usd_per_million is not None and self.output_usd_per_million is not None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QP_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://qp_reader:querypilot-local-reader@127.0.0.1:5432/querypilot"
    )
    state_url: SecretStr = SecretStr("sqlite+aiosqlite:///.local/querypilot.db")
    dialect: Literal["postgres", "snowflake"] = "postgres"
    report_date: date = date(2026, 1, 1)
    fiscal_start_month: int = Field(default=1, ge=1, le=12)
    browser_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    public_demo: bool = False
    queue_enabled: bool = False
    enable_sql: bool = True
    live_enabled: bool = False
    live_access_token: SecretStr | None = None
    models: list[ModelConfig] = []
    daily_cost_limit_usd: float = Field(default=5, gt=0, le=1000)
    rate_per_minute: int = Field(default=28, ge=1, le=120)
    database_concurrency: int = Field(default=4, ge=1, le=12)
    max_active_runs: int = Field(default=8, ge=1, le=30)
    analysis_timeout: int = Field(default=75, ge=10, le=240)
    result_rows: int = Field(default=120, ge=10, le=500)
    statement_ms: int = Field(default=4500, ge=500, le=10000)
    approval_cost: float = Field(default=35000, gt=0)
    hard_plan_cost: float = Field(default=200000, gt=0)
    retention_hours: int = Field(default=24, ge=1, le=168)
    langsmith_enabled: bool = False

    @model_validator(mode="after")
    def validate_deployment(self) -> "Settings":
        driver = "postgresql+psycopg" if self.dialect == "postgres" else "snowflake"
        if make_url(self.database_url.get_secret_value()).drivername != driver:
            raise ValueError("QP_DATABASE_URL must match the configured database dialect.")
        if self.dialect == "snowflake" and self.public_demo:
            raise ValueError("The public demo requires the seeded PostgreSQL dataset.")
        if self.environment == "production" or self.queue_enabled:
            if make_url(self.state_url.get_secret_value()).drivername != "postgresql+psycopg":
                raise ValueError("Production and queued analyses require PostgreSQL for private session state.")
        if self.environment == "production":
            if "*" in self.browser_origins:
                raise ValueError("Production requires explicit browser origins.")
        if self.public_demo and self.dialect == "postgres":
            self.enable_sql = False
        if self.live_enabled and (self.public_demo or self.environment == "production"):
            if not self.live_access_token or len(self.live_access_token.get_secret_value()) < 24:
                raise ValueError("Hosted live mode requires a server-configured access token.")
            if not self.models or not all(model.priced for model in self.models):
                raise ValueError("Hosted live models require explicit positive price estimates.")
        if len({model.id for model in self.models}) != len(self.models):
            raise ValueError("Configured model IDs must be unique.")
        if self.approval_cost > self.hard_plan_cost:
            raise ValueError("The approval cost must be at or below the hard plan ceiling.")
        return self

    def available_models(self) -> dict[str, ModelConfig]:
        key_names = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "google": "GOOGLE_API_KEY"}
        return {
            model.id: model for model in self.models
            if self.live_enabled and os.environ.get(key_names[model.provider])
        }


@lru_cache
def get_settings() -> Settings:
    load_dotenv()
    return Settings()
