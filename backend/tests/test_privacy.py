import secrets
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from modelmate.api.access import MatchRequest, match_settings
from modelmate.api.app import create_app
from modelmate.config import Settings


@pytest.fixture
def visitors(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/privacy.db")
    with TestClient(app) as first:
        second = TestClient(app)
        second.portal = first.portal
        for client in (first, second):
            client.headers["X-ModelMate-Session"] = secrets.token_urlsafe(32)
        yield first, second
        second.close()


def create(client, **overrides):
    config = {"eval_enabled": False, "move_delay_ms": 1000, "max_plies": 4} | overrides
    response = client.post("/api/matches", json=config)
    assert response.status_code == 200, response.text
    return response.json()["match_id"]


def finish(client, match_id):
    for _ in range(200):
        state = client.get(f"/api/matches/{match_id}").json()
        if state["status"] == "finished":
            return state
        time.sleep(0.02)
    pytest.fail("match did not finish")


def test_private_reads_controls_exports_and_independent_matches(visitors):
    first, second = visitors
    first_id = create(first)
    second_id = create(second)
    assert first.get(f"/api/matches/{first_id}").json()["status"] == "running"
    assert first.get("/api/matches/active").json()["match_id"] == first_id
    assert second.get("/api/matches/active").json()["match_id"] == second_id
    assert {row["match_id"] for row in second.get("/api/matches").json()} == {second_id}
    for suffix in ("", "/pgn"):
        assert second.get(f"/api/matches/{first_id}{suffix}").status_code == 404
    for action in ("pause", "resume", "stop", "visibility"):
        assert second.post(f"/api/matches/{first_id}/{action}", json={"public": True}).status_code == 404
    assert first.get("/api/matches?public_only=true").json() == []


def test_saved_games_and_analytics_are_scoped(visitors):
    first, second = visitors
    match_id = create(first, move_delay_ms=0)
    game_id = finish(first, match_id)["games"][0]["game_id"]
    for suffix in ("", "/pgn", "/review"):
        assert second.get(f"/api/games/{game_id}{suffix}").status_code == 404
    assert second.get("/api/export/games.json").json() == []
    assert second.get("/api/export/games.csv").text == ""
    assert second.get("/api/export/games.pgn").text == ""
    assert second.get("/api/analytics/leaderboard").json()["rows"] == []
    assert first.get("/api/export/games.json").json()[0]["game_id"] == game_id
    first.post(f"/api/matches/{match_id}/visibility", json={"public": True})
    assert second.get(f"/api/games/{game_id}").status_code == 200
    assert second.get("/api/export/games.json").json()[0]["game_id"] == game_id


def test_public_spectator_cannot_control_and_revocation_closes_socket(visitors):
    first, second = visitors
    match_id = create(first)
    url = f"/api/matches/{match_id}/visibility"
    assert first.post(url, json={"public": True}).json()["public"]
    assert not second.get(f"/api/matches/{match_id}").json()["can_control"]
    assert second.post(f"/api/matches/{match_id}/stop").status_code == 404
    assert second.post(url, json={"public": False}).status_code == 404
    with second.websocket_connect(f"/ws/matches/{match_id}") as socket:
        socket.send_json({"token": second.headers["X-ModelMate-Session"]})
        assert not socket.receive_json()["state"]["can_control"]
        first.post(url, json={"public": False})
        with pytest.raises(WebSocketDisconnect) as closed:
            while True:
                socket.receive_json()
        assert closed.value.code == 4404
    assert second.get(f"/api/matches/{match_id}").status_code == 404


def test_private_websocket_rejects_other_visitor(visitors):
    first, second = visitors
    match_id = create(first)
    with second.websocket_connect(f"/ws/matches/{match_id}") as socket:
        socket.send_json({"token": second.headers["X-ModelMate-Session"]})
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()


def test_missing_session_cannot_create(visitors):
    first, _ = visitors
    del first.headers["X-ModelMate-Session"]
    assert first.post("/api/matches", json={}).status_code == 401


def test_validation_does_not_echo_keys(visitors):
    first, _ = visitors
    response = first.post("/api/matches", json={"credentials": {
        "openai": {"api_key": "secret-test-key", "input_price_per_mtok": "invalid"}}})
    assert response.status_code == 422
    assert "secret-test-key" not in response.text


def test_demo_keys_are_scoped_not_serialized_or_inherited():
    from pydantic import SecretStr

    settings = Settings(_env_file=None, public_demo=True, openai_api_key=SecretStr("host-secret"))
    request = MatchRequest.model_validate({
        "white": {"kind": "openai"}, "eval_depth": 8, "max_plies": 200,
        "time_control": {"per_move_timeout_seconds": 60}, "max_cost_usd": 1,
        "credentials": {"openai": {"api_key": "visitor-secret", "input_price_per_mtok": 1,
                                   "output_price_per_mtok": 2}},
    })
    config, scoped = match_settings(request, settings)
    assert scoped.openai_api_key.get_secret_value() == "visitor-secret"
    assert settings.openai_api_key.get_secret_value() == "host-secret"
    assert "visitor-secret" not in config.model_dump_json()
    assert "credentials" not in config.model_dump()
    assert scoped.anthropic_api_key is None


@pytest.mark.parametrize("override", [
    {"white": {"kind": "llamacpp"}}, {"white": {"kind": "random", "options": {"think_ms": 999999}}},
    {"num_games": 3}, {"eval_depth": 30}, {"white": {"kind": "openai"}},
])
def test_demo_rejects_unbounded_or_server_funded_requests(override):
    from fastapi import HTTPException

    request = MatchRequest.model_validate({"eval_depth": 8, "max_plies": 200,
                                          "time_control": {"per_move_timeout_seconds": 60}} | override)
    with pytest.raises(HTTPException):
        match_settings(request, Settings(_env_file=None, public_demo=True))


def test_persisted_access_survives_app_restart(tmp_path):
    database = f"sqlite:///{tmp_path}/restart.db"
    token = secrets.token_urlsafe(32)
    with TestClient(create_app(database)) as first:
        first.headers["X-ModelMate-Session"] = token
        match_id = create(first, move_delay_ms=0)
        game_id = finish(first, match_id)["games"][0]["game_id"]
    with TestClient(create_app(database)) as restarted:
        assert restarted.get(f"/api/games/{game_id}").status_code == 404
        restarted.headers["X-ModelMate-Session"] = token
        assert restarted.get(f"/api/games/{game_id}").status_code == 200


def test_public_demo_defaults_limits_and_no_server_key_fallback(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, public_demo=True, demo_max_live_matches=1)
    monkeypatch.setattr("modelmate.api.app.get_settings", lambda: settings)
    with TestClient(create_app(f"sqlite:///{tmp_path}/demo.db")) as client:
        client.headers["X-ModelMate-Session"] = secrets.token_urlsafe(32)
        config = client.get("/api/config/defaults").json()
        config["eval_enabled"] = False
        response = client.post("/api/matches", json=config)
        assert response.status_code == 200, response.text
        client.headers["X-ModelMate-Session"] = secrets.token_urlsafe(32)
        assert client.post("/api/matches", json=config).status_code == 429
        assert client.post("/api/matches", content="x" * 17000).status_code == 413


def test_showcase_is_a_legal_checkmate():
    import json
    from pathlib import Path

    import chess

    fixture = Path(__file__).resolve().parents[2] / "frontend/src/lib/showcase.json"
    data = json.loads(fixture.read_text())
    board = chess.Board()
    for notation in data["moves"]:
        move = chess.Move.from_uci(notation)
        assert move in board.legal_moves
        board.push(move)
    assert board.is_checkmate()
    assert board.result() == data["result"]


async def test_provider_clients_use_independent_keys_and_release_them(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from pydantic import SecretStr

    from modelmate.agents.llm import OpenAIAgent

    clients = []

    def fake_client(**kwargs):
        client = SimpleNamespace(api_key=kwargs["api_key"], close=AsyncMock())
        clients.append(client)
        return client

    monkeypatch.setattr("openai.AsyncOpenAI", fake_client)
    first = OpenAIAgent(settings=Settings(_env_file=None, openai_api_key=SecretStr("first-secret")))
    second = OpenAIAgent(settings=Settings(_env_file=None, openai_api_key=SecretStr("second-secret")))
    assert clients[0].api_key == "first-secret"
    assert clients[1].api_key == "second-secret"
    assert "secret" not in str(first.describe())
    await first.close()
    assert clients[0].api_key == ""
    assert clients[1].api_key == "second-secret"
    await second.close()
    assert first._client is None and second._client is None
    for client in clients:
        client.close.assert_awaited_once()
