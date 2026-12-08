"""Application settings, loaded from environment variables / .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "ResearchRAG"
    data_dir: Path = Path("./data")
    allow_self_registration: bool = True  # if False, only admins can create accounts
    users_can_upload: bool = True  # if False, only admins can upload papers

    # --- Auth ---
    jwt_secret: str = "CHANGE-ME-in-.env-use-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 8

    # --- Bootstrap admin (created on first start if no admin exists) ---
    admin_username: str = "admin"
    admin_password: str = "admin123"
    admin_email: str = "admin@example.com"

    # --- RAG ---
    embedding_provider: str = "default"  # default | openai | hash
    embedding_model: str = "text-embedding-3-small"  # used when provider=openai
    chunk_size: int = 1000  # characters
    chunk_overlap: int = 200
    top_k: int = 5
    max_upload_mb: int = 25

    # --- LLM (any OpenAI-compatible endpoint: OpenAI, Ollama, Groq, LM Studio...) ---
    llm_provider: str = "none"  # openai | none (extractive fallback, no API key needed)
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.1

    @property
    def database_url(self) -> str:
        return f"sqlite:///{(self.data_dir / 'app.db').as_posix()}"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    s.chroma_dir.mkdir(parents=True, exist_ok=True)
    return s
