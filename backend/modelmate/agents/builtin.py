"""Free, offline agents: a random legal-move bot and a simple material-greedy bot.

They exist for testing and for running the full arena without any paid credentials.
They compute legal moves themselves from the FEN, so they work in both experiment modes.
"""

from __future__ import annotations

import asyncio
import random

import chess

from .base import AgentResponse, ChessAgent, MoveRequest

PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


class RandomAgent(ChessAgent):
    """Plays a uniformly random legal move."""

    kind = "random"
    provider = "builtin"

    def __init__(self, label: str = "Random", seed: int | None = None, think_ms: int = 150, **_: object):
        super().__init__(label=label, model=None)
        self._rng = random.Random(seed)
        self._think_ms = think_ms

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        await asyncio.sleep(self._think_ms / 1000)
        board = chess.Board(request.fen)
        moves = [m.uci() for m in board.legal_moves]
        move = self._rng.choice(moves)
        return AgentResponse(move=move, commentary="A random legal move.", confidence=round(1 / len(moves), 3),
                             raw=move)


class HeuristicAgent(ChessAgent):
    """One-ply greedy bot: prefers mate, then captures by value, checks, and centralisation.

    Deliberately weak but plays recognisable chess, which makes demo games watchable.
    """

    kind = "heuristic"
    provider = "builtin"

    def __init__(self, label: str = "Greedy", seed: int | None = None, think_ms: int = 250, **_: object):
        super().__init__(label=label, model=None)
        self._rng = random.Random(seed)
        self._think_ms = think_ms

    def _score(self, board: chess.Board, move: chess.Move) -> tuple[float, str]:
        score = self._rng.random() * 0.5
        reason = "Developing and keeping options open."
        if board.is_capture(move):
            victim = board.piece_at(move.to_square)
            value = PIECE_VALUES[victim.piece_type] if victim else 1  # en passant
            attacker = board.piece_at(move.from_square)
            score += value * 10 - (PIECE_VALUES[attacker.piece_type] if attacker else 0)
            reason = f"Capturing material on {chess.square_name(move.to_square)}."
        if move.promotion:
            score += PIECE_VALUES[move.promotion] * 8
            reason = "Promoting the pawn."
        board.push(move)
        try:
            if board.is_checkmate():
                return 10_000, "Delivering checkmate."
            if board.is_check():
                score += 2
                if reason.startswith("Developing"):
                    reason = "Giving check to keep the initiative."
            # Avoid leaving the moved piece en prise to a cheaper attacker (very rough).
            if board.is_attacked_by(board.turn, move.to_square) and not board.is_attacked_by(
                not board.turn, move.to_square
            ):
                piece = board.piece_at(move.to_square)
                score -= PIECE_VALUES[piece.piece_type] * 9 if piece else 0
            if board.can_claim_draw():
                score -= 3
        finally:
            board.pop()
        file, rank = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        score += (3.5 - abs(3.5 - file)) * 0.15 + (3.5 - abs(3.5 - rank)) * 0.15
        return score, reason

    async def choose_move(self, request: MoveRequest) -> AgentResponse:
        await asyncio.sleep(self._think_ms / 1000)
        board = chess.Board(request.fen)
        scored = [(self._score(board, m), m) for m in board.legal_moves]
        (best_score, reason), best = max(scored, key=lambda t: t[0][0])
        return AgentResponse(move=best.uci(), commentary=reason, confidence=0.6 if best_score > 5 else 0.3,
                             raw=best.uci())
