"""Agent registry: maps an agent `kind` to a factory and availability metadata.

To add a new competitor, implement `ChessAgent` and call `register(...)`; the game
controller and API pick it up automatically.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..config import Settings, get_settings
from .base import ChessAgent
from .builtin import HeuristicAgent, RandomAgent
from .llm import AnthropicAgent, LlamaCppAgent, OpenAIAgent
from .stockfish_agent import StockfishAgent


@dataclass
class AgentKindInfo:
    kind: str
    label: str
    provider: str
    paid: bool
    factory: Callable[..., ChessAgent]
    default_model: Callable[[Settings], str | None]
    availability: Callable[[Settings], str | None]  # returns reason when unavailable
    reasoning_options: Callable[[Settings], list[str]] = lambda s: []

    def to_dict(self, s: Settings) -> dict:
        reason = self.availability(s)
        return {"kind": self.kind, "label": self.label, "provider": self.provider,
                "default_model": self.default_model(s), "available": reason is None,
                "unavailable_reason": reason, "paid": self.paid, "reasoning_options": self.reasoning_options(s)}


_REGISTRY: dict[str, AgentKindInfo] = {}


def register(info: AgentKindInfo) -> None:
    _REGISTRY[info.kind] = info


def get_info(kind: str) -> AgentKindInfo:
    if kind not in _REGISTRY:
        raise KeyError(f"Unknown agent kind: {kind}")
    return _REGISTRY[kind]


def list_agents(settings: Settings | None = None) -> list[dict]:
    s = settings or get_settings()
    return [i.to_dict(s) for i in _REGISTRY.values()]


def _paid_reason(s: Settings, key_present: bool, key_name: str, priced: bool) -> str | None:
    if not s.allow_paid_api:
        return "Paid APIs disabled (set ALLOW_PAID_API=true to authorize spending)"
    if not key_present:
        return f"{key_name} is not set"
    if not priced:
        return "Token prices not configured; spending limits cannot be enforced"
    return None


def _opts(raw: str) -> list[str]:
    return [o.strip() for o in raw.split(",") if o.strip()]


register(AgentKindInfo("random", "Random", "builtin", False, RandomAgent, lambda s: None, lambda s: None))
register(AgentKindInfo("heuristic", "Greedy Bot", "builtin", False, HeuristicAgent, lambda s: None, lambda s: None))
register(AgentKindInfo(
    "stockfish", "Stockfish", "engine", False, StockfishAgent, lambda s: "skill-5",
    lambda s: None if s.resolved_stockfish_path() else "Stockfish binary not found (set STOCKFISH_PATH)"))
register(AgentKindInfo(
    "openai", "OpenAI", "openai", True, OpenAIAgent, lambda s: s.openai_model,
    lambda s: _paid_reason(s, s.openai_api_key is not None, "OPENAI_API_KEY",
                           s.openai_input_price_per_mtok is not None and s.openai_output_price_per_mtok is not None),
    lambda s: _opts(s.openai_reasoning_options)))
register(AgentKindInfo(
    "anthropic", "Claude", "anthropic", True, AnthropicAgent, lambda s: s.anthropic_model,
    lambda s: _paid_reason(s, s.anthropic_api_key is not None, "ANTHROPIC_API_KEY",
                           s.anthropic_input_price_per_mtok is not None
                           and s.anthropic_output_price_per_mtok is not None),
    lambda s: _opts(s.anthropic_reasoning_options)))
register(AgentKindInfo("llamacpp", "Local LLM (llama.cpp)", "local", False, LlamaCppAgent,
                       lambda s: s.llamacpp_model, lambda s: None))


def create_agent(kind: str, *, model: str | None = None, label: str | None = None,
                 reasoning_effort: str | None = None, max_output_tokens: int | None = None,
                 options: dict | None = None, seed: int | None = None,
                 settings: Settings | None = None) -> ChessAgent:
    info = get_info(kind)
    reason = info.availability(settings or get_settings())
    if reason:
        raise ValueError(f"Agent '{kind}' unavailable: {reason}")
    kwargs: dict = dict(options or {})
    if settings is not None and kind in ("openai", "anthropic"):
        kwargs["settings"] = settings
    if label:
        kwargs["label"] = label
    if kind in ("random", "heuristic"):
        kwargs.setdefault("seed", seed)
    else:
        if model:
            kwargs["model"] = model
        if kind != "stockfish":
            kwargs["reasoning_effort"] = reasoning_effort
            kwargs["max_output_tokens"] = max_output_tokens
    return info.factory(**kwargs)
