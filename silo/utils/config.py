"""Application settings loaded from environment / .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Agency identity ──────────────────────────────────────────────────────
    agency_name: str = Field(default="Unrivaled Agency")

    # ── Notion workspace IDs (Unrivaled Agency HQ — hardcoded) ───────────────
    notion_hq_page_id: str = Field(default="32cbfc7e-fd66-8136-ba99-c80c690e87b8")
    notion_client_roster_db_id: str = Field(default="8e8239ef-5c80-4d55-a75c-9e2bd15c0966")

    # ── Anthropic ────────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(default="")
    default_model: str = Field(default="claude-sonnet-4-6")
    orchestrator_model: str = Field(default="claude-sonnet-4-6")
    strategy_model: str = Field(default="claude-opus-4-6")

    # ── Database ─────────────────────────────────────────────────────────────
    database_url: str = Field(default="sqlite+aiosqlite:///./data/silo.db")

    # ── Integrations ─────────────────────────────────────────────────────────
    notion_api_key: str = Field(default="")
    buffer_access_token: str = Field(default="")
    instagram_access_token: str = Field(default="")
    instagram_app_id: str = Field(default="")
    instagram_app_secret: str = Field(default="")
    linkedin_access_token: str = Field(default="")
    tiktok_access_token: str = Field(default="")
    ga4_property_id: str = Field(default="")
    ga4_service_account_json: str = Field(default="")

    # ── Notifications ────────────────────────────────────────────────────────
    slack_webhook_url: str = Field(default="")
    make_webhook_url: str = Field(default="")
    smtp_host: str = Field(default="smtp.gmail.com")
    smtp_port: int = Field(default=587)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    email_from: str = Field(default="hello@youragency.com")

    # ── App behaviour ────────────────────────────────────────────────────────
    enable_hitl: bool = Field(default=True)
    log_level: str = Field(default="INFO")
    environment: str = Field(default="development")


# Singleton — import this everywhere
settings = Settings()
