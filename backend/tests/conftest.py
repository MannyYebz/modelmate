from __future__ import annotations

import asyncio

import pytest

from modelmate.agents.base import AgentError, AgentResponse, ChessAgent, MoveRequest, Usage
from modelmate.schemas import AgentSpec, MatchConfig, TimeControl


class ScriptedAgent(ChessAgent):
    """Returns a scripted sequence of responses; records every request it receives."""

    kind = "scripted"

    def __init__(self, script, label: str = "Scripted", delay: float = 0.0):
        super().__init__(label=label, model="script-1")
        self.script = list(script)
        self.requests: list[MoveRequest] = []
        self.delay = delay

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        item = self.script.pop(0) if self.script else "pass"
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(request)
        if isinstance(item, AgentResponse):
            return item
        return AgentResponse(move=item, commentary=f"playing {item}", confidence=0.5, raw=item,
                             usage=Usage(input_tokens=10, output_tokens=5, cost_usd=0.001))


def make_config(**kw) -> MatchConfig:
    base = dict(white=AgentSpec(kind="random"), black=AgentSpec(kind="random"), move_delay_ms=0,
                eval_enabled=False, time_control=TimeControl())
    base.update(kw)
    return MatchConfig(**base)


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch, tmp_path):
    """Tests never inherit a developer .env that might authorise paid APIs."""
    from modelmate.config import get_settings

    monkeypatch.setenv("ALLOW_PAID_API", "false")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def config_factory():
    return make_config


__all__ = ["AgentError", "ScriptedAgent", "make_config"]
