"""Independent spectator evaluator.

Runs Stockfish *outside* the players' context. Its output goes to spectators and analytics
only; the game controller never passes it into a `MoveRequest`.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import chess
import chess.engine

from ..config import get_settings
from ..logging_setup import get_logger
from .quality import centipawn_loss, classify, move_accuracy, score_to_cp

log = get_logger(__name__)


@dataclass
class Evaluation:
    ply: int
    cp: int | None
    mate: int | None
    depth: int
    best_move_uci: str | None
    cp_loss: int | None = None
    quality: str | None = None
    accuracy: float | None = None

    @property
    def white_cp(self) -> int:
        return score_to_cp(self.cp, self.mate)

    def to_dict(self) -> dict:
        return {"ply": self.ply, "cp": self.cp, "mate": self.mate, "depth": self.depth,
                "best_move_uci": self.best_move_uci, "cp_loss": self.cp_loss, "quality": self.quality,
                "accuracy": None if self.accuracy is None else round(self.accuracy, 1)}


class SpectatorEvaluator:
    def __init__(self, depth: int = 12, path: str | None = None):
        self.depth = depth
        self._path = path or get_settings().resolved_stockfish_path()
        self._engine: chess.engine.UciProtocol | None = None
        self._lock = asyncio.Lock()

    @property
    def available(self) -> bool:
        return self._path is not None

    async def start(self) -> None:
        if self._engine is None and self._path:
            s = get_settings()
            _, self._engine = await chess.engine.popen_uci(self._path)
            await self._engine.configure({"Threads": s.stockfish_threads, "Hash": s.stockfish_hash_mb})

    async def evaluate(self, board: chess.Board, ply: int) -> Evaluation | None:
        if not self.available:
            return None
        async with self._lock:
            await self.start()
            assert self._engine is not None
            if board.is_game_over():
                return self._terminal_eval(board, ply)
            info = await self._engine.analyse(board, chess.engine.Limit(depth=self.depth))
        score = info["score"].white()
        pv = info.get("pv") or []
        return Evaluation(ply=ply, cp=score.score(), mate=score.mate(), depth=int(info.get("depth", self.depth)),
                          best_move_uci=pv[0].uci() if pv else None)

    @staticmethod
    def _terminal_eval(board: chess.Board, ply: int) -> Evaluation:
        if board.is_checkmate():
            # The side to move has been mated; report it as a decisive (clamped) score.
            cp = -2000 if board.turn == chess.WHITE else 2000
            return Evaluation(ply=ply, cp=cp, mate=None, depth=0, best_move_uci=None)
        return Evaluation(ply=ply, cp=0, mate=None, depth=0, best_move_uci=None)

    @staticmethod
    def annotate(prev: Evaluation, cur: Evaluation, played_uci: str, mover_is_white: bool) -> None:
        """Fill cp_loss / quality on `cur` for the move that led to it."""
        loss = centipawn_loss(prev.white_cp, cur.white_cp, mover_is_white)
        cur.cp_loss = loss
        cur.quality = classify(loss, played_best=prev.best_move_uci == played_uci)
        cur.accuracy = move_accuracy(prev.white_cp, cur.white_cp, mover_is_white)

    async def close(self) -> None:
        if self._engine is not None:
            try:
                await self._engine.quit()
            except Exception:  # noqa: BLE001
                pass
            self._engine = None
