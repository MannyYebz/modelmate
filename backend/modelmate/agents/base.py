"""The common agent interface.

Every competitor (LLM, engine, or test bot) implements `ChessAgent.choose_move`. The game
controller only ever talks to this interface, so new models are added by registering a
factory in `modelmate.agents.registry` without touching the controller.

Fair-play contract: a `MoveRequest` contains only what the rules allow a player to know
(position, history, own color, legal moves in assisted mode, own clock, and feedback on the
agent's *own* rejected attempts). It never contains engine evaluations or opponent commentary.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

Color = Literal["white", "black"]
ExperimentMode = Literal["assisted", "unassisted"]


@dataclass(frozen=True)
class MoveRequest:
    fen: str
    color: Color
    move_history_uci: list[str]
    move_history_san: list[str]
    legal_moves_uci: list[str] | None  # None in unassisted mode
    remaining_time_ms: int | None
    increment_ms: int
    mode: ExperimentMode
    attempt: int = 1  # 1-based
    max_attempts: int = 3
    previous_errors: list[str] = field(default_factory=list)  # own rejected attempts this turn
    starting_fen: str | None = None


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cost_usd: float = 0.0

    def __iadd__(self, other: Usage) -> Usage:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.reasoning_tokens += other.reasoning_tokens
        self.cost_usd += other.cost_usd
        return self


@dataclass
class AgentResponse:
    """What an agent returned. `move` is unvalidated: the controller decides legality."""

    move: str | None
    commentary: str | None = None
    confidence: float | None = None
    raw: str | None = None
    usage: Usage = field(default_factory=Usage)
    served_model: str | None = None
    error: str | None = None  # parse error or provider-reported problem


class AgentError(Exception):
    """A failure talking to the agent backend (network, auth, rate limit, refusal...)."""

    def __init__(self, message: str, usage: Usage | None = None, retryable: bool = True):
        super().__init__(message)
        self.usage = usage or Usage()
        self.retryable = retryable


class ChessAgent(ABC):
    kind: str = "base"
    provider: str = "builtin"
    paid: bool = False

    def __init__(self, label: str, model: str | None = None):
        self.label = label
        self.model = model

    @property
    def participant_id(self) -> str:
        """Stable identity used for analytics and leaderboards."""
        return f"{self.kind}:{self.model}" if self.model else self.kind

    @abstractmethod
    async def choose_move(self, request: MoveRequest) -> AgentResponse: ...

    async def close(self) -> None:  # noqa: B027 - optional hook
        """Release resources (engine processes, HTTP clients)."""

    def describe(self) -> dict:
        return {"kind": self.kind, "label": self.label, "model": self.model, "provider": self.provider,
                "participant_id": self.participant_id}
