import shutil

import chess
import pytest

from modelmate.analytics.elo import MIN_GAMES_FOR_ELO, elo_with_uncertainty, fit_ratings
from modelmate.evaluator.quality import centipawn_loss, classify, move_accuracy, win_percent
from modelmate.evaluator.stockfish_eval import SpectatorEvaluator


def test_centipawn_loss_from_mover_pov():
    assert centipawn_loss(50, -100, mover_is_white=True) == 150
    assert centipawn_loss(50, -100, mover_is_white=False) == 0
    assert centipawn_loss(-30, 200, mover_is_white=False) == 230
    assert centipawn_loss(5000, -5000, mover_is_white=True) == 2000  # clamped to +-1000


def test_classification_thresholds():
    assert classify(0, True) == "best"
    assert [classify(x, False) for x in (5, 40, 90, 250, 400)] == [
        "excellent", "good", "inaccuracy", "mistake", "blunder"]


def test_win_percent_and_accuracy_bounds():
    assert win_percent(0) == pytest.approx(50)
    assert win_percent(1000) > 95
    assert move_accuracy(0, 0, True) == pytest.approx(100, abs=0.01)
    assert move_accuracy(300, -300, True) < 40


def test_elo_requires_minimum_games():
    games = [("a", "b", 1.0)] * 3
    assert all(v["elo"] is None for v in elo_with_uncertainty(games).values())


def test_elo_orders_stronger_player_higher():
    games = [("a", "b", 1.0)] * 8 + [("b", "a", 0.0)] * 6 + [("a", "b", 0.5)] * 2
    assert len(games) >= MIN_GAMES_FOR_ELO
    r = fit_ratings(games)
    assert r["a"] > r["b"]
    est = elo_with_uncertainty(games, samples=50)
    assert est["a"]["ci_low"] <= est["a"]["elo"] <= est["a"]["ci_high"]


@pytest.mark.skipif(not (shutil.which("stockfish") or shutil.os.path.exists("/usr/games/stockfish")),
                    reason="stockfish not installed")
async def test_spectator_evaluator_finds_mate_in_one():
    ev = SpectatorEvaluator(depth=8)
    try:
        board = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
        e = await ev.evaluate(board, ply=0)
        assert e.mate == 1 and e.best_move_uci == "d1d8"
    finally:
        await ev.close()
