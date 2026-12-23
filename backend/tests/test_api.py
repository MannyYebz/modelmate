"""API + WebSocket integration with free agents."""

import secrets

import pytest
from fastapi.testclient import TestClient

from modelmate.api.app import create_app
from modelmate.config import get_settings


@pytest.fixture
def client(tmp_path):
    app = create_app(database_url=f"sqlite:///{tmp_path}/test.db")
    with TestClient(app) as c:
        c.headers["X-ModelMate-Session"] = secrets.token_urlsafe(32)
        yield c


def test_health_and_agents(client):
    assert client.get("/api/health").json()["status"] == "ok"
    agents = {a["kind"]: a for a in client.get("/api/agents").json()}
    assert agents["random"]["available"] and agents["heuristic"]["available"]
    # Paid APIs stay locked unless explicitly authorised.
    assert not agents["openai"]["available"] and not agents["anthropic"]["available"]
    assert "ALLOW_PAID_API" in agents["anthropic"]["unavailable_reason"]


def test_paid_agent_rejected_without_authorization(client):
    r = client.post("/api/matches", json={"white": {"kind": "anthropic"}, "black": {"kind": "random"}})
    assert r.status_code == 400


def test_invalid_fen_rejected(client):
    r = client.post("/api/matches", json={"start_fen": "not a fen"})
    assert r.status_code == 422


def test_full_match_over_websocket_and_exports(client):
    cfg = {"white": {"kind": "heuristic", "options": {"think_ms": 0}},
           "black": {"kind": "random", "options": {"think_ms": 0}},
           "move_delay_ms": 0, "eval_enabled": False, "num_games": 2, "seed": 7}
    match = client.post("/api/matches", json=cfg).json()
    mid = match["match_id"]
    seen = set()
    with client.websocket_connect(f"/ws/matches/{mid}") as ws:
        ws.send_json({"token": client.headers["X-ModelMate-Session"]})
        first = ws.receive_json()
        assert first["type"] == "state"
        final = None
        for _ in range(20000):
            msg = ws.receive_json()
            seen.add(msg["type"])
            if msg["type"] == "match_over":
                final = ws.receive_json()
                break
    assert {"move", "thinking", "game_over", "match_over"} <= seen
    state = final["state"]
    assert state["status"] == "finished" and len(state["games"]) == 2
    # Colors alternate between games.
    assert state["games"][0]["white_label"] == state["games"][1]["black_label"]
    pgn = client.get(f"/api/matches/{mid}/pgn")
    assert pgn.status_code == 200 and pgn.text.count("[Event ") == 2
    gid = state["games"][0]["game_id"]
    detail = client.get(f"/api/games/{gid}").json()
    assert detail["config"]["mode"] == "assisted" and detail["moves"]
    lb = client.get("/api/analytics/leaderboard").json()["rows"]
    assert {r["participant_id"] for r in lb} == {"heuristic", "random"}
    assert sum(r["games"] for r in lb) == 4
    assert client.get("/api/export/games.csv").text.startswith("game_id,")
    assert len(client.get("/api/export/games.json").json()) == 2


def test_pause_resume_stop(client):
    cfg = {"white": {"kind": "random"}, "black": {"kind": "random"}, "move_delay_ms": 200, "eval_enabled": False}
    mid = client.post("/api/matches", json=cfg).json()["match_id"]
    assert client.post(f"/api/matches/{mid}/pause").json()["status"] == "paused"
    assert client.post(f"/api/matches/{mid}/resume").json()["status"] == "running"
    assert client.post(f"/api/matches/{mid}/stop").json()["status"] == "stopped"
    assert client.get("/api/matches/active").json()["match_id"] == mid


@pytest.mark.parametrize("eval_enabled", [False, True])
def test_post_game_review(client, eval_enabled):
    if eval_enabled and not get_settings().resolved_stockfish_path():
        pytest.skip("stockfish not installed")
    cfg = {"white": {"kind": "heuristic", "options": {"think_ms": 0}},
           "black": {"kind": "random", "options": {"think_ms": 0}}, "move_delay_ms": 0, "eval_depth": 6,
           "eval_enabled": eval_enabled, "seed": 2}
    mid = client.post("/api/matches", json=cfg).json()["match_id"]
    import time
    for _ in range(300):
        st = client.get(f"/api/matches/{mid}").json()
        if st["status"] == "finished":
            break
        time.sleep(0.1)
    gid = st["games"][0]["game_id"]
    rv = client.get(f"/api/games/{gid}/review").json()
    assert set(rv["sides"]) == {"white", "black"}
    assert bool(rv["key_moments"]) is eval_enabled
    assert all(k["cp_loss"] is not None for k in rv["key_moments"])
