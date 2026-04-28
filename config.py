"""Application settings loaded from environment variables."""

import os
from typing import List

from dotenv import load_dotenv
from pydantic import ConfigDict
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    """Application settings from environment variables."""
    TELEGRAM_BOT_TOKEN: str
    USER_IDS: str = ""
    DATABASE_URL: str = "sqlite:////app/data/expenses.db"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3.5:9b"
    TRANSCRIPTION_SERVICE_URL: str = "http://localhost:8001/transcribe_text"
    LOG_LEVEL: str = "INFO"

    @property
    def allowed_user_ids(self) -> List[int]:
        """Parse comma-separated user IDs."""
        if not self.USER_IDS:
            return []
        return [int(uid.strip()) for uid in self.USER_IDS.split(",") if uid.strip()]

    model_config = ConfigDict(env_file=".env", extra="ignore")


settings = Settings()
