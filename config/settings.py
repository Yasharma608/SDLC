from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Anthropic Claude
    anthropic_api_key: str = Field(..., description="Anthropic API key")
    claude_model: str = Field("claude-sonnet-4-6", description="Claude model ID")

    # JIRA
    jira_url: str = Field(..., description="JIRA instance base URL")
    jira_user: str = Field(..., description="JIRA user email")
    jira_token: str = Field(..., description="JIRA API token")

    # Git
    git_repo_path: str = Field(..., description="Absolute path to the target git repository")
    git_branch_prefix: str = Field("feature/", description="Prefix for auto-created branches")

    # Database (optional)
    db_url: str | None = Field(None, description="SQLAlchemy database URL for schema sync")

    # Pipeline behaviour
    max_code_retries: int = Field(2, description="Max code generation retries on test failure")
    log_level: str = Field("INFO", description="Logging level")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Lazily load and cache settings. Fails only when first called, not at import time."""
    return Settings()


# Proxy object — attribute access triggers lazy load
class _SettingsProxy:
    def __getattr__(self, name: str):
        return getattr(get_settings(), name)


settings = _SettingsProxy()
