import asyncio

import chess
import pytest

from modelmate.agents.base import AgentResponse, ChessAgent, Usage
from modelmate.analytics.elo import elo_with_uncertainty, fit_ratings
from modelmate.config import Settings
from modelmate.controller.game import GameController, resolve_move
from modelmate.manager import MatchManager
from modelmate.schemas import AgentSpec, MatchConfig
from modelmate.tournament import runner as tournament_module


@pytest.mark.parametrize("notation", ["--", "Z0", "@@@@"])
def test_san_null_moves_are_rejected(notation):
    with pytest.raises(ValueError):
        resolve_move(chess.Board(), notation)


async def test_null_response_cannot_skip_a_turn():
    class NullAgent(ChessAgent):
        async def choose_move(self, request):
            return AgentResponse(move="--")

    config = MatchConfig(eval_enabled=False, move_delay_ms=0, max_plies=1, max_invalid_attempts=1)
    controller = GameController(
        game_id="null-move", index=0, config=config,
        white=NullAgent("white"), black=NullAgent("black"),
    )
    snapshot = await controller.run()
    assert snapshot["termination"] == "forfeit_invalid_moves"
    assert snapshot["moves"] == []


async def test_rejected_replacement_preserves_running_match(monkeypatch):
    monkeypatch.setattr(
        "modelmate.agents.registry.get_settings", lambda: Settings(_env_file=None, allow_paid_api=False)
    )
    manager = MatchManager(None)
    original = manager.create(MatchConfig(eval_enabled=False, move_delay_ms=1000))
    try:
        with pytest.raises(ValueError, match="unavailable"):
            manager.create(MatchConfig(white=AgentSpec(kind="anthropic"), eval_enabled=False))
        assert original.status == "running"
        assert not original._stop
    finally:
        await manager.shutdown()


@pytest.mark.parametrize(
    ("match_cap", "tournament_cap", "expected_cost", "termination"),
    [
        (0.05, None, 0.1, "budget_exceeded"),
        (0.05, 10.0, 0.1, "budget_exceeded"),
        (10.0, 0.05, 0.1, "budget_exceeded"),
        (None, 0.05, 0.1, "budget_exceeded"),
        (None, None, 0.4, "max_plies"),
    ],
)
async def test_tournament_preserves_per_match_cap(monkeypatch, match_cap, tournament_cap, expected_cost, termination):
    class CostedAgent(ChessAgent):
        kind = "mock-costed"

        async def choose_move(self, request):
            return AgentResponse(move=request.legal_moves_uci[0], usage=Usage(cost_usd=0.1))

    monkeypatch.setattr("modelmate.manager._build_agent", lambda spec, seed, settings=None: CostedAgent(spec.label))
    config = tournament_module.TournamentConfig(
        participants=[AgentSpec(kind="random", label="A"), AgentSpec(kind="random", label="B")],
        games_per_pairing=1,
        max_cost_usd=tournament_cap,
        base=MatchConfig(max_cost_usd=match_cap, max_plies=4, move_delay_ms=0, eval_enabled=False),
    )
    result = await tournament_module.run_tournament(config, None)
    assert result["total_cost_usd"] == pytest.approx(expected_cost)
    assert result["matches"][0]["games"][0]["termination"] == termination


@pytest.mark.parametrize("resume", [False, True])
async def test_pause_blocks_new_retry_requests(resume):
    entered = asyncio.Event()
    release = asyncio.Event()
    retried = asyncio.Event()

    class RetryAgent(ChessAgent):
        async def choose_move(self, request):
            if request.attempt == 1:
                entered.set()
                await release.wait()
                return AgentResponse(move="e2e5")
            retried.set()
            return AgentResponse(move="e2e4")

    config = MatchConfig(eval_enabled=False, move_delay_ms=0)
    controller = GameController(
        game_id="pause-retry", index=0, config=config,
        white=RetryAgent("white"), black=RetryAgent("black"),
    )
    task = asyncio.create_task(controller.run())
    try:
        await asyncio.wait_for(entered.wait(), timeout=2)
        controller.pause()
        release.set()
        try:
            await asyncio.wait_for(retried.wait(), timeout=0.1)
        except TimeoutError:
            pass
        assert not retried.is_set(), "A new request started while paused"
        if resume:
            controller.resume()
            await asyncio.wait_for(retried.wait(), timeout=2)
    finally:
        controller.stop()
        await asyncio.wait_for(task, timeout=2)
    assert retried.is_set() is resume


def test_self_play_does_not_change_relative_rating():
    balanced = [("A", "B", 0.5)] * 10
    baseline = fit_ratings(balanced)
    with_self_play = fit_ratings(balanced + [("A", "A", 0.5)] * 10)
    assert with_self_play == pytest.approx(baseline)


def test_self_play_does_not_count_toward_elo_eligibility():
    games = [("A", "B", 0.5)] * 9 + [("A", "A", 0.5)] * 10 + [("C", "C", 0.5)] * 10
    estimates = elo_with_uncertainty(games, samples=10)
    assert estimates["A"]["games"] == estimates["B"]["games"] == 9
    assert estimates["C"]["games"] == 0
    assert all(estimate["elo"] is None for estimate in estimates.values())


def test_self_play_does_not_change_bootstrap_intervals():
    games = [("A", "B", 1.0)] * 10 + [("A", "B", 0.0)] * 5
    baseline = elo_with_uncertainty(games, samples=20)
    assert elo_with_uncertainty(games + [("A", "A", 0.5)] * 10, samples=20) == baseline


def test_self_play_only_has_no_rating():
    games = [("A", "A", 0.5)] * 10
    assert fit_ratings(games) == {}
    assert elo_with_uncertainty(games) == {"A": {"elo": None, "ci_low": None, "ci_high": None, "games": 0}}


async def test_valid_replacement_stops_previous_match():
    manager = MatchManager(None)
    config = MatchConfig(eval_enabled=False, move_delay_ms=1000)
    original = manager.create(config)
    try:
        replacement = manager.create(config)
        assert original.status == "stopped"
        assert manager.active() is replacement
        assert replacement.status == "running"
    finally:
        await manager.shutdown()


async def test_failed_replacement_start_preserves_active_match(monkeypatch):
    manager = MatchManager(None)
    config = MatchConfig(eval_enabled=False, move_delay_ms=1000)
    original = manager.create(config)

    def fail_start(self):
        raise RuntimeError("storage unavailable")

    monkeypatch.setattr("modelmate.manager.MatchRunner.start", fail_start)
    try:
        with pytest.raises(RuntimeError, match="storage unavailable"):
            manager.create(config)
        assert manager.active() is original
        assert original.status == "running"
        assert len(manager.matches) == 1
    finally:
        await manager.shutdown()
