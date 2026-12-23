"""Application settings loaded from environment variables (and an optional .env file).

Model identifiers live here and only here. Every agent reads its default model from
`Settings`, so upgrading a model is a one-line `.env` change, never a code change.
"""

from __future__ import annotations

import shutil
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    # --- server -----------------------------------------------------------------
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"
    log_json: bool = False
    public_demo: bool = False
    demo_max_live_matches: int = Field(default=2, ge=1, le=10)
    demo_max_matches: int = Field(default=200, ge=1)

    # --- storage ----------------------------------------------------------------
    database_url: str = "sqlite:///./data/modelmate.db"
    pgn_dir: Path = Path("./data/pgn")

    # --- safety: paid APIs are off unless explicitly authorized -------------------
    allow_paid_api: bool = Field(
        default=False,
        description="Must be true before any paid API agent (OpenAI/Anthropic) may be used.",
    )
    default_max_cost_usd: float = 2.0

    # --- OpenAI -----------------------------------------------------------------
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    # Verify against https://developers.openai.com/api/docs/models before use.
    openai_model: str = "gpt-6.2-astra"
    openai_reasoning_options: str = "low,medium,high"
    # USD per 1M tokens; used only for *estimated* cost. Set from the pricing page.
    openai_input_price_per_mtok: float | None = None
    openai_output_price_per_mtok: float | None = None

    # --- Anthropic --------------------------------------------------------------
    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_reasoning_options: str = "low,medium,high,xhigh,max"
    anthropic_input_price_per_mtok: float | None = 4.0
    anthropic_output_price_per_mtok: float | None = 20.0
    # Server-side refusal fallback (another model may answer a refused request).
    # Every move records the model that actually served it.
    anthropic_refusal_fallback: bool = True

    # --- llama.cpp (OpenAI-compatible server) -----------------------------------
    llamacpp_base_url: str = "http://localhost:8080/v1"
    llamacpp_model: str = "local-model"
    llamacpp_api_key: str = "sk-no-key-required"

    # --- Stockfish --------------------------------------------------------------
    stockfish_path: str | None = None
    stockfish_threads: int = 1
    stockfish_hash_mb: int = 64

    # --- MLflow (optional) ------------------------------------------------------
    mlflow_tracking_uri: str | None = None
    mlflow_experiment: str = "modelmate"

    def resolved_stockfish_path(self) -> str | None:
        """Return the Stockfish binary, searching PATH and common install locations."""
        candidates = [self.stockfish_path, shutil.which("stockfish"), "/usr/games/stockfish",
                      "/usr/local/bin/stockfish", "/opt/homebrew/bin/stockfish"]
        for c in candidates:
            if c and Path(c).exists():
                return c
        return None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
