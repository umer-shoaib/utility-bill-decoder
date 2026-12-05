"""Central configuration, read from environment / source/.env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(SOURCE_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- model providers -------------------------------------------------
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    # Only models from the challenge's allowed list may be called (enforced in app/llm/client.py).
    primary_provider: str = "gemini"
    primary_model: str = "gemini-3.5-flash-lite"
    # used only if a reader fails permanently (e.g. free-tier daily quota): "provider:model", empty = none
    primary_fallback: str = "openai:gpt-5-mini"
    secondary_provider: str = "openai"
    secondary_model: str = "gpt-5-mini"
    secondary_fallback: str = "openai:gpt-4.1-mini"
    # third independent reader, only called when primary/secondary disagree
    tiebreak_provider: str = "gemini"
    tiebreak_model: str = "gemini-3.1-flash-lite"
    tiebreak_fallback: str = "openai:gpt-4.1-mini"
    # targeted crop re-check of still-disputed fields
    verifier_provider: str = "openai"
    verifier_model: str = "gpt-5-mini"
    # model used to write Level 2 answers / classify chat intents
    reasoning_provider: str = "openai"
    reasoning_model: str = "gpt-5-mini"
    # comma-separated allow-list; any other model ID is refused before a request is made
    allowed_models: str = ("gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash,gemini-3.1-flash-lite,"
                           "gpt-4.1-mini,gpt-5-mini,claude-haiku-4-5")
    # set to false to disable the independent secondary extractor
    enable_secondary: bool = True
    enable_ocr: bool = True

    # --- reliability -----------------------------------------------------
    max_retries: int = 4
    max_concurrency: int = 4
    api_timeout_seconds: float = 240.0
    max_verification_rounds: int = 2

    # --- storage ---------------------------------------------------------
    database_url: str = Field(default=f"sqlite:///{(SOURCE_DIR / 'cache' / 'app.db').as_posix()}")
    cache_dir: Path = SOURCE_DIR / "cache"
    log_dir: Path = SOURCE_DIR / "logs"
    data_dir: Path = SOURCE_DIR / "data"
    output_dir: Path = SOURCE_DIR.parent / "output"
    prompts_dir: Path = SOURCE_DIR / "prompts"
    configs_dir: Path = SOURCE_DIR / "configs"

    # --- API -------------------------------------------------------------
    max_upload_bytes: int = 15 * 1024 * 1024
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    def key_for(self, provider: str) -> str | None:
        return {"openai": self.openai_api_key, "gemini": self.gemini_api_key}.get(provider)

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.cache_dir, s.log_dir):
        Path(d).mkdir(parents=True, exist_ok=True)
    return s
