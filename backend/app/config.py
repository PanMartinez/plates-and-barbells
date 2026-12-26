"""Application settings, read from environment variables (and a local .env file)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = Field(default="development", description="development, test or production")
    database_url: str = "postgresql+psycopg://localhost/plates"

    # The Phase 1 single user, created on first start when no user exists.
    initial_username: str | None = None
    initial_password: SecretStr | None = None
    initial_timezone: str = "Europe/Warsaw"

    # Plan packages imported on first start through the normal import path.
    initial_data_dir: Path = REPO_ROOT
    initial_training_plan: str = "training-plan.json"
    initial_meal_plan: str = "meal-plan.json"

    # Served to AI models by the API and the MCP server.
    authoring_guide: Path = REPO_ROOT / "docs" / "ai-authoring-guide.md"

    # Comma-separated list of allowed browser origins, for example https://app.example.com
    # NoDecode: without it, pydantic-settings expects the variable to hold JSON.
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    session_token_days: int = 90
    login_max_failures: int = 5
    login_window_seconds: int = 15 * 60
    login_lockout_seconds: int = 15 * 60

    # Public base URL of the API, used in links such as JSON Schema $id values.
    public_base_url: str = "http://localhost:8000"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value

    @property
    def is_development(self) -> bool:
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
