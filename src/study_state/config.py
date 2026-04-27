"""Runtime configuration for the study-state project."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    notion_token: str = Field(..., alias="NOTION_TOKEN", min_length=1)
    notion_topics_db_id: str = Field(..., alias="NOTION_TOPICS_DB_ID", min_length=1)
    notion_past_exams_db_id: str = Field(..., alias="NOTION_PAST_EXAMS_DB_ID", min_length=1)
    notion_sessions_db_id: str = Field(..., alias="NOTION_SESSIONS_DB_ID", min_length=1)
    notion_exams_db_id: str = Field(..., alias="NOTION_EXAMS_DB_ID", min_length=1)
    study_state_api_key: str = Field(..., alias="STUDY_STATE_API_KEY", min_length=12)
    data_dir: Path = Field(default=Path("data"), alias="STUDY_STATE_DATA_DIR")


def load_settings() -> Settings:
    """Load settings with Pydantic's standard validation errors."""

    return Settings()  # type: ignore[call-arg]
