"""LLM adapters with the provider SDK calls mocked: no network, no paid API usage."""

from types import SimpleNamespace

import pytest

from modelmate.agents.base import AgentError, MoveRequest
from modelmate.config import get_settings

REQ = MoveRequest(fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", color="white",
                  move_history_uci=[], move_history_san=[], legal_moves_uci=["e2e4"], remaining_time_ms=None,
                  increment_ms=0, mode="assisted")
GOOD = '{"move": "e2e4", "commentary": "Center.", "confidence": 0.8}'


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-openai")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic")
    monkeypatch.setenv("OPENAI_INPUT_PRICE_PER_MTOK", "1")
    monkeypatch.setenv("OPENAI_OUTPUT_PRICE_PER_MTOK", "10")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def test_openai_agent_parses_and_costs(monkeypatch):
    from modelmate.agents.llm import OpenAIAgent

    agent = OpenAIAgent(reasoning_effort="low")
    captured = {}

    async def fake_create(**kw):
        captured.update(kw)
        return SimpleNamespace(output_text=GOOD, status="completed", model="served-model",
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=2000,
                                                     output_tokens_details=SimpleNamespace(reasoning_tokens=1500)))

    monkeypatch.setattr(agent._client.responses, "create", fake_create)
    r = await agent.choose_move(REQ)
    assert r.move == "e2e4" and r.served_model == "served-model"
    assert r.usage.reasoning_tokens == 1500 and r.usage.cost_usd == pytest.approx(0.001 + 0.02)
    assert captured["reasoning"] == {"effort": "low"} and captured["text"]["format"]["strict"] is True
    assert "tools" not in captured  # fair play: no tools offered
    assert captured["model"] == get_settings().openai_model


async def test_anthropic_agent_parses_structured_output(monkeypatch):
    from modelmate.agents.llm import AnthropicAgent

    agent = AnthropicAgent(reasoning_effort="medium")
    captured = {}

    async def fake_create(**kw):
        captured.update(kw)
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                               content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text=GOOD)],
                               usage=SimpleNamespace(input_tokens=1_000_000, output_tokens=0))

    monkeypatch.setattr(agent._client.beta.messages, "create", fake_create)
    monkeypatch.setattr(agent._client.messages, "create", fake_create)
    r = await agent.choose_move(REQ)
    assert r.move == "e2e4" and r.commentary == "Center."
    assert r.usage.cost_usd == pytest.approx(get_settings().anthropic_input_price_per_mtok)
    assert captured["output_config"]["effort"] == "medium"
    assert captured["output_config"]["format"]["type"] == "json_schema"
    assert "tools" not in captured


async def test_anthropic_refusal_is_reported_not_raised(monkeypatch):
    from modelmate.agents.llm import AnthropicAgent

    agent = AnthropicAgent()

    async def fake_create(**kw):
        return SimpleNamespace(stop_reason="refusal", model="m", content=[],
                               usage=SimpleNamespace(input_tokens=5, output_tokens=0))

    monkeypatch.setattr(agent._client.beta.messages, "create", fake_create)
    monkeypatch.setattr(agent._client.messages, "create", fake_create)
    r = await agent.choose_move(REQ)
    assert r.move is None and r.error == "model refused"


async def test_llamacpp_connection_error_is_agent_error(monkeypatch):
    import httpx
    import openai

    from modelmate.agents.llm import LlamaCppAgent

    agent = LlamaCppAgent()

    async def boom(**kw):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://localhost:8080/v1"))

    monkeypatch.setattr(agent._client.chat.completions, "create", boom)
    with pytest.raises(AgentError, match="llama.cpp"):
        await agent.choose_move(REQ)


def test_missing_key_raises(monkeypatch):
    from modelmate.agents.llm import OpenAIAgent

    monkeypatch.delenv("OPENAI_API_KEY")
    get_settings.cache_clear()
    with pytest.raises(AgentError):
        OpenAIAgent()
