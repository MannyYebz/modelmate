"""Stockfish as an optional *benchmark opponent* (separate from the spectator evaluator)."""

from __future__ import annotations

import chess
import chess.engine

from ..config import get_settings
from .base import AgentError, AgentResponse, ChessAgent, MoveRequest


class StockfishAgent(ChessAgent):
    kind = "stockfish"
    provider = "engine"

    def __init__(self, label: str = "Stockfish", skill_level: int = 5, depth: int | None = None,
                 movetime_ms: int = 200, model: str | None = None, **_: object):
        super().__init__(label=label, model=model or f"skill-{skill_level}")
        self.skill_level = int(skill_level)
        self.depth = depth
        self.movetime_ms = movetime_ms
        self._engine: chess.engine.UciProtocol | None = None

    async def _ensure(self) -> chess.engine.UciProtocol:
        if self._engine is None:
            path = get_settings().resolved_stockfish_path()
            if not path:
                raise AgentError("Stockfish binary not found", retryable=False)
            _, self._engine = await chess.engine.popen_uci(path)
            await self._engine.configure({"Skill Level": max(0, min(20, self.skill_level)), "Threads": 1})
        return self._engine

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        engine = await self._ensure()
        board = chess.Board(request.fen)
        limit = chess.engine.Limit(depth=self.depth) if self.depth else chess.engine.Limit(
            time=self.movetime_ms / 1000)
        result = await engine.play(board, limit)
        if result.move is None:
            raise AgentError("Stockfish returned no move", retryable=False)
        return AgentResponse(move=result.move.uci(), commentary=None, confidence=None, raw=result.move.uci(),
                             served_model=self.model)

    async def close(self) -> None:
        if self._engine is not None:
            try:
                await self._engine.quit()
            except Exception:  # noqa: BLE001 - engine may already be gone
                pass
            self._engine = None
