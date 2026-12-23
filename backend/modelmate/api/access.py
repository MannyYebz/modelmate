"""Anonymous browser ownership and bounded public-demo configuration."""

from __future__ import annotations

import hashlib
import re
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from ..agents.registry import get_info
from ..config import Settings
from ..schemas import MatchConfig


def owner_id(token: str | None) -> str | None:
    if isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token):
        return hashlib.sha256(token.encode()).hexdigest()
    return None


class ProviderCredentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr = Field(min_length=1, max_length=512)
    input_price_per_mtok: float = Field(gt=0, le=1000, allow_inf_nan=False)
    output_price_per_mtok: float = Field(gt=0, le=10000, allow_inf_nan=False)

    @field_validator("api_key")
    @classmethod
    def valid_key(cls, value: SecretStr) -> SecretStr:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{8,512}", value.get_secret_value()):
            raise ValueError("API key must contain only letters, numbers, dots, underscores or hyphens")
        return value


class MatchRequest(MatchConfig):
    credentials: dict[Literal["openai", "anthropic"], ProviderCredentials] = Field(default_factory=dict, exclude=True)


class VisibilityRequest(BaseModel):
    public: bool


def match_settings(body: MatchRequest, settings: Settings) -> tuple[MatchConfig, Settings]:
    config = MatchConfig.model_validate(body.model_dump())
    overrides: dict = {}
    if settings.public_demo:
        overrides.update(openai_api_key=None, anthropic_api_key=None, openai_base_url=None,
                         allow_paid_api=False, anthropic_refusal_fallback=False)
        if (config.num_games > 2 or config.max_plies > 300 or config.eval_depth > 10
                or config.move_delay_ms > 2000 or config.time_control.per_move_timeout_seconds > 60
                or config.max_invalid_attempts > 3):
            raise HTTPException(400, "Demo limits: 2 games, 300 plies, evaluation depth 10, delay 2000ms, "
                                "move timeout 60s, 3 invalid attempts.")
        for spec in (config.white, config.black):
            if spec.kind == "llamacpp":
                raise HTTPException(400, "Local model endpoints are unavailable on the public demo")
            allowed = {"skill_level"} if spec.kind == "stockfish" else set()
            if set(spec.options) - allowed:
                raise HTTPException(400, "Custom agent options are unavailable on the public demo")
            if "skill_level" in spec.options:
                value = spec.options["skill_level"]
                if type(value) is not int or not 0 <= value <= 20:
                    raise HTTPException(400, "Stockfish skill must be an integer from 0 to 20")
            if (spec.max_output_tokens or 0) > 4096:
                raise HTTPException(400, "Demo output limit is 4096 tokens per move")
            if spec.kind in ("openai", "anthropic"):
                spec.max_output_tokens = spec.max_output_tokens or 1024
                if spec.kind not in body.credentials:
                    raise HTTPException(400, "Supply your own API key and token prices for each paid provider")
    for provider, credentials in body.credentials.items():
        overrides.update({f"{provider}_api_key": credentials.api_key,
                          f"{provider}_input_price_per_mtok": credentials.input_price_per_mtok,
                          f"{provider}_output_price_per_mtok": credentials.output_price_per_mtok,
                          "allow_paid_api": True})
    scoped = settings.model_copy(update=overrides)
    for spec in (config.white, config.black):
        reason = get_info(spec.kind).availability(scoped)
        if reason:
            raise HTTPException(400, f"Agent '{spec.kind}' unavailable: {reason}")
    if any(spec.kind in ("openai", "anthropic") for spec in (config.white, config.black)):
        if config.max_cost_usd is None or not 0 < config.max_cost_usd <= 5:
            raise HTTPException(400, "Paid matches require an estimated spend cap above $0 and at most $5")
    return config, scoped
