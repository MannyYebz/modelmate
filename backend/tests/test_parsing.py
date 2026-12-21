"""Robust parsing of model responses."""

from modelmate.agents.base import MoveRequest
from modelmate.agents.prompt import SYSTEM_PROMPT, build_user_prompt, parse_move_response


def test_parses_clean_json():
    r = parse_move_response('{"move": "e2e4", "commentary": "Center.", "confidence": 0.85}')
    assert (r.move, r.commentary, r.confidence, r.error) == ("e2e4", "Center.", 0.85, None)


def test_parses_fenced_json():
    r = parse_move_response('Here you go:\n```json\n{"move": "g1f3", "commentary": "x", "confidence": 1}\n```')
    assert r.move == "g1f3"


def test_parses_json_embedded_in_prose():
    r = parse_move_response('I will play {"move": "d2d4", "commentary": "ok", "confidence": 0.4} thanks')
    assert r.move == "d2d4"


def test_confidence_is_clamped_and_optional():
    assert parse_move_response('{"move": "e2e4", "confidence": 7}').confidence == 1.0
    assert parse_move_response('{"move": "e2e4", "confidence": "high"}').confidence is None
    assert parse_move_response('{"move": "e2e4"}').confidence is None


def test_errors_never_raise():
    for bad in [None, "", "   ", "e2e4", "[1,2]", '{"commentary": "no move"}', '{"move": 42}', "{broken"]:
        r = parse_move_response(bad)
        assert r.move is None and r.error


def test_prompt_contains_required_context_assisted():
    req = MoveRequest(fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", color="black",
                      move_history_uci=["e2e4"], move_history_san=["e4"], legal_moves_uci=["e7e5", "c7c5"],
                      remaining_time_ms=60000, increment_ms=2000, mode="assisted")
    p = build_user_prompt(req)
    assert "BLACK" in p and req.fen in p and "1. e4" in p and "e7e5 c7c5" in p and "60.0s" in p


def test_prompt_unassisted_has_no_legal_moves():
    req = MoveRequest(fen="8/8/8/8/8/8/8/K6k w - - 0 1", color="white", move_history_uci=[], move_history_san=[],
                      legal_moves_uci=None, remaining_time_ms=None, increment_ms=0, mode="unassisted")
    p = build_user_prompt(req)
    assert "Legal moves (UCI)" not in p and "not provided" in p


def test_system_prompt_forbids_tools_and_private_reasoning():
    assert "no tools" in SYSTEM_PROMPT.lower()
    assert "private" in SYSTEM_PROMPT.lower()
