"""Chess rule handling in the controller's move resolution."""

import chess
import pytest

from modelmate.controller.game import resolve_move


def test_accepts_legal_uci():
    board = chess.Board()
    move, note = resolve_move(board, "e2e4")
    assert move == chess.Move.from_uci("e2e4") and note is None


def test_uci_is_case_and_whitespace_tolerant():
    move, _ = resolve_move(chess.Board(), "  E2E4 ")
    assert move.uci() == "e2e4"


def test_rejects_illegal_uci():
    with pytest.raises(ValueError, match="not a legal move"):
        resolve_move(chess.Board(), "e2e5")


def test_rejects_garbage():
    with pytest.raises(ValueError):
        resolve_move(chess.Board(), "the knight jumps")


def test_rejects_empty():
    with pytest.raises(ValueError, match="empty"):
        resolve_move(chess.Board(), "   ")


def test_san_fallback_is_reported():
    move, note = resolve_move(chess.Board(), "Nf3")
    assert move.uci() == "g1f3" and note and "SAN" in note


def test_promotion_requires_piece_letter():
    board = chess.Board("8/P7/8/8/8/8/8/k6K w - - 0 1")
    with pytest.raises(ValueError):
        resolve_move(board, "a7a8")
    move, _ = resolve_move(board, "a7a8q")
    assert move.promotion == chess.QUEEN


def test_castling_uci():
    board = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    move, _ = resolve_move(board, "e1g1")
    assert board.is_castling(move)


def test_cannot_move_into_check():
    board = chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")
    with pytest.raises(ValueError):
        resolve_move(board, "e1e2x")  # malformed
    with pytest.raises(ValueError):
        resolve_move(board, "e1d2")  # d2 attacked by the rook on e2? rook on e2 attacks d2 -> illegal
