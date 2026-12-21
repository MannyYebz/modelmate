"""Pydantic models for match configuration (mirrors docs/API_CONTRACT.md)."""

from __future__ import annotations

from typing import Any, Literal

import chess
from pydantic import BaseModel, Field, field_validator

AgentKind = Literal["random", "heuristic", "stockfish", "openai", "anthropic", "llamacpp"]


class AgentSpec(BaseModel):
    kind: AgentKind
    model: str | None = None
    label: str | None = None
    reasoning_effort: str | None = None
    max_output_tokens: int | None = Field(default=None, ge=16, le=128_000)
    options: dict[str, Any] = Field(default_factory=dict)


class TimeControl(BaseModel):
    initial_seconds: float | None = Field(default=None, ge=1)
    increment_seconds: float = Field(default=0, ge=0)
    per_move_timeout_seconds: float = Field(default=180, gt=0, le=3600)


class MatchConfig(BaseModel):
    white: AgentSpec = Field(default_factory=lambda: AgentSpec(kind="heuristic"))
    black: AgentSpec = Field(default_factory=lambda: AgentSpec(kind="random"))
    num_games: int = Field(default=1, ge=1, le=200)
    alternate_colors: bool = True
    time_control: TimeControl = Field(default_factory=TimeControl)
    move_delay_ms: int = Field(default=600, ge=0, le=60_000)
    start_fen: str | None = None
    eval_enabled: bool = True
    eval_depth: int = Field(default=12, ge=1, le=30)
    mode: Literal["assisted", "unassisted"] = "assisted"
    max_invalid_attempts: int = Field(default=3, ge=1, le=10)
    max_cost_usd: float | None = Field(default=None, ge=0)
    seed: int | None = None
    max_plies: int = Field(default=600, ge=1, le=2000)

    @field_validator("start_fen")
    @classmethod
    def _valid_fen(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        try:
            board = chess.Board(v.strip())
        except ValueError as e:
            raise ValueError(f"Invalid FEN: {e}") from e
        if not board.is_valid():
            raise ValueError("FEN describes an illegal position")
        if board.is_game_over():
            raise ValueError("FEN describes a finished game")
        return board.fen()
