"""Language-model competitors: OpenAI, Anthropic and llama.cpp (OpenAI-compatible).

All three share `SYSTEM_PROMPT`/`build_user_prompt` so every model receives identical
instructions. None of them is given tools: no engine, no search, no databases.
"""

from __future__ import annotations

from typing import Any

from ..config import Settings, get_settings
from ..logging_setup import get_logger
from .base import AgentError, AgentResponse, ChessAgent, MoveRequest, Usage
from .prompt import MOVE_SCHEMA, SYSTEM_PROMPT, build_user_prompt, parse_move_response

log = get_logger(__name__)


def estimate_cost(input_tokens: int, output_tokens: int, in_price: float | None, out_price: float | None) -> float:
    """Estimated USD cost from per-million-token prices. Output tokens include reasoning tokens."""
    if in_price is None or out_price is None:
        return 0.0
    return input_tokens / 1e6 * in_price + output_tokens / 1e6 * out_price


class LLMAgent(ChessAgent):
    paid = True

    def __init__(self, label: str, model: str, reasoning_effort: str | None = None,
                 max_output_tokens: int | None = None, temperature: float | None = None, **_: object):
        super().__init__(label=label, model=model)
        self.reasoning_effort = reasoning_effort
        self.max_output_tokens = max_output_tokens
        self.temperature = temperature

    def describe(self) -> dict:
        d = super().describe()
        d.update(reasoning_effort=self.reasoning_effort, max_output_tokens=self.max_output_tokens)
        return d

    async def close(self) -> None:
        client = getattr(self, "_client", None)
        if client:
            try:
                await client.close()
            finally:
                client.api_key = ""
                self._client = None


class OpenAIAgent(LLMAgent):
    kind = "openai"
    provider = "openai"

    def __init__(self, label: str = "OpenAI", model: str | None = None,
                 settings: Settings | None = None, **kw: Any):
        s = settings or get_settings()
        super().__init__(label=label, model=model or s.openai_model, **kw)
        from openai import AsyncOpenAI

        if s.openai_api_key is None:
            raise AgentError("OPENAI_API_KEY is not set", retryable=False)
        self._client = AsyncOpenAI(api_key=s.openai_api_key.get_secret_value(), base_url=s.openai_base_url,
                                   max_retries=2)
        self._prices = (s.openai_input_price_per_mtok, s.openai_output_price_per_mtok)

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        import openai

        params: dict[str, Any] = dict(
            model=self.model,
            instructions=SYSTEM_PROMPT,
            input=build_user_prompt(request),
            max_output_tokens=self.max_output_tokens or 16000,
            store=False,
            text={"format": {"type": "json_schema", "name": "chess_move", "schema": MOVE_SCHEMA, "strict": True}},
        )
        if self.reasoning_effort:
            params["reasoning"] = {"effort": self.reasoning_effort}
        try:
            resp = await self._client.responses.create(**params)
        except openai.AuthenticationError as e:
            raise AgentError("OpenAI authentication failed", retryable=False) from e
        except openai.NotFoundError as e:
            raise AgentError(f"OpenAI model not found: {self.model}", retryable=False) from e
        except openai.RateLimitError as e:
            raise AgentError("OpenAI rate limited") from e
        except openai.APIStatusError as e:
            raise AgentError(f"OpenAI API error {e.status_code}") from e
        except openai.APIConnectionError as e:
            raise AgentError("OpenAI connection error") from e
        u = resp.usage
        usage = Usage()
        if u is not None:
            usage.input_tokens = u.input_tokens or 0
            usage.output_tokens = u.output_tokens or 0
            details = getattr(u, "output_tokens_details", None)
            usage.reasoning_tokens = getattr(details, "reasoning_tokens", 0) or 0
            usage.cost_usd = estimate_cost(usage.input_tokens, usage.output_tokens, *self._prices)
        parsed = parse_move_response(resp.output_text)
        if resp.status == "incomplete":
            parsed.error = parsed.error or "response incomplete (max_output_tokens reached?)"
        parsed.usage, parsed.served_model = usage, getattr(resp, "model", self.model)
        return parsed


class AnthropicAgent(LLMAgent):
    kind = "anthropic"
    provider = "anthropic"

    def __init__(self, label: str = "Claude", model: str | None = None,
                 settings: Settings | None = None, **kw: Any):
        s = settings or get_settings()
        super().__init__(label=label, model=model or s.anthropic_model, **kw)
        import anthropic

        if s.anthropic_api_key is None:
            raise AgentError("ANTHROPIC_API_KEY is not set", retryable=False)
        self._client = anthropic.AsyncAnthropic(api_key=s.anthropic_api_key.get_secret_value(), max_retries=2)
        self._prices = (s.anthropic_input_price_per_mtok, s.anthropic_output_price_per_mtok)
        self._fallback = s.anthropic_refusal_fallback

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        import anthropic

        output_config: dict[str, Any] = {"format": {"type": "json_schema", "schema": MOVE_SCHEMA}}
        if self.reasoning_effort:
            output_config["effort"] = self.reasoning_effort
        params: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_output_tokens or 16000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_prompt(request)}],
            output_config=output_config,
        )
        try:
            if self._fallback:
                resp = await self._client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
            else:
                resp = await self._client.messages.create(**params)
        except anthropic.AuthenticationError as e:
            raise AgentError("Anthropic authentication failed", retryable=False) from e
        except anthropic.NotFoundError as e:
            raise AgentError(f"Anthropic model not found: {self.model}", retryable=False) from e
        except anthropic.RateLimitError as e:
            raise AgentError("Anthropic rate limited") from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"Anthropic API error {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise AgentError("Anthropic connection error") from e
        usage = Usage(input_tokens=resp.usage.input_tokens or 0, output_tokens=resp.usage.output_tokens or 0)
        usage.cost_usd = estimate_cost(usage.input_tokens, usage.output_tokens, *self._prices)
        if resp.stop_reason == "refusal":
            return AgentResponse(move=None, usage=usage, served_model=resp.model, error="model refused")
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        parsed = parse_move_response(text)
        if resp.stop_reason == "max_tokens":
            parsed.error = parsed.error or "hit max_tokens"
        parsed.usage, parsed.served_model = usage, resp.model
        return parsed


class LlamaCppAgent(LLMAgent):
    """Local model served by llama.cpp's OpenAI-compatible `llama-server` (default port 8080)."""

    kind = "llamacpp"
    provider = "local"
    paid = False

    def __init__(self, label: str = "Local LLM", model: str | None = None, base_url: str | None = None, **kw: Any):
        s = get_settings()
        super().__init__(label=label, model=model or s.llamacpp_model, **kw)
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(base_url=base_url or s.llamacpp_base_url, api_key=s.llamacpp_api_key,
                                   max_retries=1)

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        import openai

        params: dict[str, Any] = dict(
            model=self.model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": build_user_prompt(request)}],
            max_tokens=self.max_output_tokens or 1024,
            response_format={"type": "json_schema",
                             "json_schema": {"name": "chess_move", "schema": MOVE_SCHEMA, "strict": True}},
        )
        if self.temperature is not None:
            params["temperature"] = self.temperature
        try:
            resp = await self._client.chat.completions.create(**params)
        except openai.APIConnectionError as e:
            raise AgentError("Cannot reach llama.cpp server (is llama-server running on port 8080?)") from e
        except openai.APIStatusError as e:
            raise AgentError(f"llama.cpp error {e.status_code}") from e
        usage = Usage()
        if resp.usage:
            usage.input_tokens = resp.usage.prompt_tokens or 0
            usage.output_tokens = resp.usage.completion_tokens or 0
        content = resp.choices[0].message.content if resp.choices else None
        parsed = parse_move_response(content)
        parsed.usage, parsed.served_model = usage, resp.model or self.model
        return parsed
