"""
Application configuration using pydantic-settings.
All values are read from environment variables or .env file.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────
    database_url: str = Field(
        default="postgresql+asyncpg://videorag:videorag_dev@localhost:5432/videorag",
        description="Async PostgreSQL connection string",
    )

    # ── Redis / Celery ─────────────────────────────────────────
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL for Celery broker/backend",
    )

    # ── Storage Paths ──────────────────────────────────────────
    upload_dir: str = Field(default="/app/uploads")
    frames_dir: str = Field(default="/app/frames")
    faiss_index_path: str = Field(default="/app/faiss_index")

    # ── LLM ────────────────────────────────────────────────────
    llm_provider: str = Field(default="ollama", pattern="^(ollama|openai)$")
    llm_model: str = Field(default="llama3")
    ollama_base_url: str = Field(default="http://host.docker.internal:11434")
    openai_api_key: str = Field(default="")

    # ── ML Models ──────────────────────────────────────────────
    embedding_model: str = Field(default="all-MiniLM-L6-v2")
    whisper_model: str = Field(default="base")

    # ── Processing ─────────────────────────────────────────────
    frame_interval_seconds: int = Field(default=5, ge=1, le=60)
    chunk_duration_seconds: int = Field(default=60, ge=10, le=600)
    max_upload_size_mb: int = Field(default=500, ge=1, le=5000)

    # ── Diarization ─────────────────────────────────────────────
    huggingface_token: str = Field(default="")
    enable_diarization: bool = Field(default=False)

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache()
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()


settings = get_settings()
