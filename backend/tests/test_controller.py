"""Game controller: termination, invalid responses, timeouts, clocks, controls, fair play."""

import asyncio

import chess
import pytest

from modelmate.agents.base import AgentError, AgentResponse, Usage
from modelmate.controller.game import Budget, GameController
from modelmate.schemas import TimeControl

from .conftest import ScriptedAgent, make_config


def controller(white, black, **cfg):
    events = []

    async def sink(e):
        events.append(e)

    gc = GameController(game_id="g1", index=0, config=make_config(**cfg), white=white, black=black, emit=sink)
    return gc, events


async def test_fools_mate_is_checkmate():
    w = ScriptedAgent(["f2f3", "g2g4"])
    b = ScriptedAgent(["e7e5", "d8h4"])
    gc, events = controller(w, b)
    snap = await gc.run()
    assert snap["result"] == "0-1" and snap["termination"] == "checkmate"
    assert snap["white"]["status"] == "lost" and snap["black"]["status"] == "won"
    assert [e["type"] for e in events].count("move") == 4
    assert events[-1]["type"] == "game_over"
    assert '[Result "0-1"]' in snap["pgn"] and "Qh4#" in snap["pgn"]


async def test_stalemate_detected():
    # Black to move would be stalemated after Qc7?? Use a position one move from stalemate.
    fen = "7k/8/6Q1/8/8/8/8/K7 w - - 0 1"
    w = ScriptedAgent(["g6f7"])  # Qf7 stalemates the h8 king
    b = ScriptedAgent([])
    gc, _ = controller(w, b, start_fen=fen)
    snap = await gc.run()
    assert snap["result"] == "1/2-1/2" and snap["termination"] == "stalemate"


async def test_insufficient_material_draw():
    fen = "8/8/8/4k3/8/8/1r6/K7 w - - 0 1"
    gc, _ = controller(ScriptedAgent(["a1b2"]), ScriptedAgent([]), start_fen=fen)
    snap = await gc.run()
    assert snap["termination"] == "insufficient_material" and snap["result"] == "1/2-1/2"


async def test_threefold_repetition_draw():
    w = ScriptedAgent(["g1f3", "f3g1", "g1f3", "f3g1"])
    b = ScriptedAgent(["g8f6", "f6g8", "g8f6", "f6g8"])
    gc, _ = controller(w, b)
    snap = await gc.run()
    assert snap["termination"] == "threefold_repetition" and snap["result"] == "1/2-1/2"


async def test_three_invalid_attempts_forfeit():
    w = ScriptedAgent(["e2e5", "zzz", AgentResponse(move=None, raw="??", error="not json")])
    b = ScriptedAgent([])
    gc, events = controller(w, b, max_invalid_attempts=3)
    snap = await gc.run()
    assert snap["result"] == "0-1" and snap["termination"] == "forfeit_invalid_moves"
    invalid = [e for e in events if e["type"] == "invalid_move"]
    assert [e["attempt"] for e in invalid] == [1, 2, 3]
    assert len(gc.invalid_log) == 3 and {i.kind for i in gc.invalid_log} == {"illegal", "parse"}
    assert snap["white"]["invalid_attempts"] == 3


async def test_invalid_then_valid_recovers_with_feedback():
    w = ScriptedAgent(["e2e5", "e2e4", "f1c4", "d1h5", "h5f7"])
    b = ScriptedAgent(["e7e5", "b8c6", "g8f6"])
    gc, _ = controller(w, b)
    snap = await gc.run()
    assert snap["termination"] == "checkmate" and snap["result"] == "1-0"
    second = w.requests[1]
    assert second.attempt == 2 and second.previous_errors and "e2e5" in second.previous_errors[0]
    assert snap["moves"][0]["attempts"] == 2


async def test_configurable_invalid_limit():
    gc, _ = controller(ScriptedAgent(["bad"]), ScriptedAgent([]), max_invalid_attempts=1)
    snap = await gc.run()
    assert snap["termination"] == "forfeit_invalid_moves" and len(gc.invalid_log) == 1


async def test_per_move_timeout_counts_as_invalid_attempt():
    slow = ScriptedAgent(["e2e4"] * 3, delay=0.3)
    gc, _ = controller(slow, ScriptedAgent([]), time_control=TimeControl(per_move_timeout_seconds=0.05),
                       max_invalid_attempts=2)
    snap = await gc.run()
    assert snap["termination"] == "agent_error" or snap["termination"] == "forfeit_invalid_moves"
    assert all(i.kind == "timeout" for i in gc.invalid_log) and len(gc.invalid_log) == 2


async def test_clock_flag_loses_on_time():
    slow = ScriptedAgent(["e2e4"], delay=2.0)
    gc, _ = controller(slow, ScriptedAgent([]), time_control=TimeControl(initial_seconds=1))
    snap = await gc.run()
    assert snap["termination"] == "timeout" and snap["result"] == "0-1"
    assert snap["white"]["clock_ms"] == 0


async def test_flag_against_lone_king_is_draw():
    fen = "8/8/8/8/8/2k5/8/KQ6 w - - 0 1"  # white flags, black has only a king
    gc, _ = controller(ScriptedAgent(["b1b2"], delay=2.0), ScriptedAgent([]), start_fen=fen,
                       time_control=TimeControl(initial_seconds=1))
    snap = await gc.run()
    assert snap["result"] == "1/2-1/2" and snap["termination"] == "timeout_vs_insufficient_material"


async def test_increment_is_added():
    w = ScriptedAgent(["e2e4"])
    b = ScriptedAgent(["bad", "bad", "bad"])
    gc, _ = controller(w, b, time_control=TimeControl(initial_seconds=60, increment_seconds=5))
    snap = await gc.run()
    assert snap["moves"][0]["clock_after_ms"] > 60_000


async def test_non_retryable_api_error_forfeits_immediately():
    w = ScriptedAgent([AgentError("auth failed", retryable=False), "e2e4"])
    gc, _ = controller(w, ScriptedAgent([]))
    snap = await gc.run()
    assert snap["termination"] == "agent_error" and len(w.requests) == 1


async def test_retryable_api_error_then_success():
    w = ScriptedAgent([AgentError("rate limited"), "f2f3", "g2g4"])
    b = ScriptedAgent(["e7e5", "d8h4"])
    gc, _ = controller(w, b)
    snap = await gc.run()
    assert snap["termination"] == "checkmate" and gc.invalid_log[0].kind == "api_error"


async def test_agent_exception_is_contained():
    w = ScriptedAgent([RuntimeError("boom")] * 3)
    gc, _ = controller(w, ScriptedAgent([]))
    snap = await gc.run()
    assert snap["termination"] == "agent_error" and snap["result"] == "0-1"


async def test_fair_play_request_contents():
    w = ScriptedAgent(["f2f3", "g2g4"])
    b = ScriptedAgent([AgentResponse(move="e7e5", commentary="SECRET OPPONENT NOTE", confidence=1.0), "d8h4"])
    gc, _ = controller(w, b, mode="assisted")
    await gc.run()
    req = w.requests[1]
    assert set(req.legal_moves_uci) == {m.uci() for m in chess.Board(req.fen).legal_moves}
    assert req.move_history_uci == ["f2f3", "e7e5"] and req.color == "white"
    dumped = repr(req)
    assert "SECRET" not in dumped and "eval" not in dumped.lower() and "best_move" not in dumped


async def test_unassisted_mode_withholds_legal_moves():
    w = ScriptedAgent(["f2f3", "g2g4"])
    b = ScriptedAgent(["e7e5", "d8h4"])
    gc, _ = controller(w, b, mode="unassisted")
    await gc.run()
    assert all(r.legal_moves_uci is None for r in w.requests + b.requests)


async def test_stop_cancels_inflight_call():
    slow = ScriptedAgent(["e2e4"], delay=10)
    gc, _ = controller(slow, ScriptedAgent([]))
    task = asyncio.create_task(gc.run())
    await asyncio.sleep(0.1)
    gc.stop()
    snap = await asyncio.wait_for(task, timeout=2)
    assert snap["termination"] == "stopped" and snap["result"] == "*"


async def test_pause_and_resume():
    w = ScriptedAgent(["f2f3", "g2g4"])
    b = ScriptedAgent(["e7e5", "d8h4"])
    gc, _ = controller(w, b, move_delay_ms=100)
    task = asyncio.create_task(gc.run())
    await asyncio.sleep(0.02)
    gc.pause()
    await asyncio.sleep(0.4)
    assert gc.status == "paused" and len(gc.moves) <= 1
    gc.resume()
    snap = await asyncio.wait_for(task, timeout=3)
    assert snap["termination"] == "checkmate"


async def test_budget_exceeded_aborts():
    expensive = AgentResponse(move="e2e4", usage=Usage(input_tokens=1, output_tokens=1, cost_usd=5.0))
    w = ScriptedAgent([expensive])
    gc = GameController(game_id="g", index=0, config=make_config(max_cost_usd=1.0), white=w,
                        black=ScriptedAgent(["e7e5"]), budget=Budget(1.0))
    snap = await gc.run()
    assert snap["termination"] == "budget_exceeded" and snap["result"] == "*" and len(snap["moves"]) == 1


async def test_token_accounting():
    w = ScriptedAgent(["f2f3", "g2g4"])
    b = ScriptedAgent(["e7e5", "d8h4"])
    gc, _ = controller(w, b)
    snap = await gc.run()
    assert snap["white"]["tokens_in"] == 20 and snap["black"]["tokens_out"] == 10
    assert snap["white"]["cost_usd"] == pytest.approx(0.002)


async def test_captured_pieces_tracked():
    w = ScriptedAgent(["e2e4", "d1h5", "h5f7"])
    b = ScriptedAgent(["d7d5", "d5e4"])
    gc, _ = controller(w, b, max_invalid_attempts=1)
    snap = await gc.run()
    assert "P" in snap["black"]["captured"] and "p" in snap["white"]["captured"]


async def test_custom_start_fen_pgn_has_setup():
    fen = "7k/8/6Q1/8/8/8/8/K7 w - - 0 1"
    gc, _ = controller(ScriptedAgent(["g6f7"]), ScriptedAgent([]), start_fen=fen)
    snap = await gc.run()
    assert '[SetUp "1"]' in snap["pgn"] and fen in snap["pgn"]
