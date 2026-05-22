"""Application configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """CodeMap runtime settings."""

    mimo_api_key: str = "demo-key"
    mimo_base_url: str = "https://api.xiaomimimo.com/v1"
    mimo_model: str = "mimo-v2.5-pro"

    depth: str = "standard"  # quick | standard | deep
    max_files_per_pass: int = 40
    daily_token_budget: int = 10_000_000

    cors_origins: str = "*"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()


# Depth presets — controls how token-heavy each run is
DEPTH_PRESETS = {
    "quick": {
        "max_files": 60,
        "chunk_lines": 250,
        "flow_traces": 1,
        "writer_max_tokens": 2000,
        "concept_extractor_enabled": False,
    },
    "standard": {
        "max_files": 200,
        "chunk_lines": 350,
        "flow_traces": 2,
        "writer_max_tokens": 3500,
        "concept_extractor_enabled": True,
    },
    "deep": {
        "max_files": 600,
        "chunk_lines": 500,
        "flow_traces": 3,
        "writer_max_tokens": 5500,
        "concept_extractor_enabled": True,
    },
}
