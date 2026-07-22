"""Application configuration loaded from environment / .env file."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    lightning_api_key: str = ""
    sec_user_agent: str = ""

    data_dir: Path = PROJECT_ROOT / "data"
    # raw_filings_dir: Path = PROJECT_ROOT / "data" / "raw_filings"
    raw_filings_dir: Path = PROJECT_ROOT / "data" / "raw_filings" / "sec-edgar-filings"
    embed_model: str = "all-MiniLM-L6-v2"
    llm_model: str = "openai/gpt-5"

    top_k: int = 6
    llm_temperature: float = 0.2

    hybrid_alpha: float = 0.5
    hybrid_hops: int = 2
    graph_cache_path: Path = PROJECT_ROOT / "data" / "semi_graph_cache.json"


def get_settings() -> Settings:
    return Settings()
