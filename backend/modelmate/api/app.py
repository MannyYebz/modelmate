"""FastAPI application: REST controls, WebSocket live feed, analytics and exports."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, Response

from .. import __version__
from ..agents.registry import list_agents
from ..analytics.metrics import participant_stats, summary
from ..analytics.review import game_review
from ..config import get_settings
from ..logging_setup import configure_logging, get_logger
from ..manager import MatchManager, MatchRunner
from ..persistence import Repository, init_db
from ..schemas import MatchConfig

log = get_logger(__name__)


def create_app(database_url: str | None = None) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    repo = Repository(init_db(database_url or settings.database_url))
    manager = MatchManager(repo)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        log.info("startup", version=__version__, stockfish=settings.resolved_stockfish_path(),
                 paid_api_allowed=settings.allow_paid_api)
        yield
        await manager.shutdown()

    app = FastAPI(title="ModelMate", version=__version__, lifespan=lifespan)
    app.state.manager = manager
    app.state.repo = repo
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=False,
                       allow_methods=["*"], allow_headers=["*"])

    def _get(match_id: str) -> MatchRunner:
        runner = manager.get(match_id)
        if not runner:
            raise HTTPException(404, "match not found (or not live in this server process)")
        return runner

    # ------------------------------------------------------------------ meta
    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok", "version": __version__, "stockfish": settings.resolved_stockfish_path() is not None,
                "paid_api_allowed": settings.allow_paid_api}

    @app.get("/api/agents")
    async def agents() -> list[dict]:
        return list_agents(settings)

    @app.get("/api/config/defaults")
    async def defaults() -> dict:
        cfg = MatchConfig(max_cost_usd=settings.default_max_cost_usd)
        return cfg.model_dump(mode="json")

    # ------------------------------------------------------------------ matches
    @app.post("/api/matches")
    async def create_match(config: MatchConfig) -> dict:
        try:
            runner = manager.create(config)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        await asyncio.sleep(0)
        return runner.snapshot()

    @app.get("/api/matches")
    async def list_matches() -> list[dict]:
        return await asyncio.to_thread(repo.list_matches)

    @app.get("/api/matches/active")
    async def active_match() -> dict:
        runner = manager.active()
        if not runner:
            raise HTTPException(404, "no active match")
        return runner.snapshot()

    @app.get("/api/matches/{match_id}")
    async def get_match(match_id: str) -> dict:
        return _get(match_id).snapshot()

    @app.post("/api/matches/{match_id}/pause")
    async def pause(match_id: str) -> dict:
        r = _get(match_id)
        r.pause()
        return r.snapshot()

    @app.post("/api/matches/{match_id}/resume")
    async def resume(match_id: str) -> dict:
        r = _get(match_id)
        r.resume()
        return r.snapshot()

    @app.post("/api/matches/{match_id}/stop")
    async def stop(match_id: str) -> dict:
        r = _get(match_id)
        r.stop()
        return r.snapshot()

    @app.get("/api/matches/{match_id}/pgn", response_class=PlainTextResponse)
    async def match_pgn(match_id: str) -> Response:
        rows = await asyncio.to_thread(repo.games_for_match, match_id)
        pgns = [g.pgn for g in rows if g.pgn]
        runner = manager.get(match_id)
        if runner and runner.current and runner.current.status != "finished":
            pgns.append(runner.current.build_pgn())  # include the game in progress
        if not pgns:
            raise HTTPException(404, "no games for this match yet")
        return _pgn_response("\n\n".join(pgns), f"modelmate-{match_id[:8]}.pgn")

    # ------------------------------------------------------------------ games
    @app.get("/api/games/{game_id}/pgn", response_class=PlainTextResponse)
    async def game_pgn(game_id: str) -> Response:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if row and row.pgn:
            return _pgn_response(row.pgn, f"modelmate-{game_id[:8]}.pgn")
        for runner in manager.matches.values():
            if runner.current and runner.current.game_id == game_id:
                return _pgn_response(runner.current.build_pgn(), f"modelmate-{game_id[:8]}.pgn")
        raise HTTPException(404, "game not found")

    @app.get("/api/games/{game_id}")
    async def game_detail(game_id: str) -> dict:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if not row:
            raise HTTPException(404, "game not found")
        return {
            "game_id": row.id, "match_id": row.match_id, "index": row.index, "white": row.white_agent,
            "black": row.black_agent, "mode": row.mode, "start_fen": row.start_fen, "result": row.result,
            "termination": row.termination, "config": row.config, "pgn": row.pgn,
            "white_stats": row.white_stats, "black_stats": row.black_stats,
            "moves": [{c: getattr(m, c) for c in ("ply", "color", "uci", "san", "fen_after", "commentary",
                                                   "confidence", "latency_ms", "tokens_in", "tokens_out",
                                                   "cost_usd", "attempts", "served_model", "eval_cp", "eval_mate",
                                                   "best_move_before", "cp_loss", "quality", "accuracy")}
                      for m in row.moves],
            "invalid_attempts": [{c: getattr(i, c) for c in ("ply", "color", "attempt", "kind", "reason", "raw")}
                                 for i in row.invalid_attempts],
        }

    @app.get("/api/games/{game_id}/review")
    async def review(game_id: str) -> dict:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if not row:
            raise HTTPException(404, "game not found")
        return game_review(row)

    # ------------------------------------------------------------------ analytics
    @app.get("/api/analytics/leaderboard")
    async def leaderboard() -> dict:
        games = await asyncio.to_thread(repo.all_games)
        return {"rows": participant_stats(games)}

    @app.get("/api/analytics/summary")
    async def analytics_summary() -> dict:
        games = await asyncio.to_thread(repo.all_games)
        return summary(games)

    @app.get("/api/export/games.json")
    async def export_json() -> Response:
        games = await asyncio.to_thread(repo.all_games)
        data = [_game_export_row(g) | {"pgn": g.pgn, "config": g.config} for g in games]
        return Response(json.dumps(data, indent=2, default=str), media_type="application/json",
                        headers={"Content-Disposition": "attachment; filename=modelmate-games.json"})

    @app.get("/api/export/games.csv")
    async def export_csv() -> Response:
        games = await asyncio.to_thread(repo.all_games)
        rows = [_game_export_row(g) for g in games]
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=modelmate-games.csv"})

    @app.get("/api/export/games.pgn", response_class=PlainTextResponse)
    async def export_pgn() -> Response:
        games = await asyncio.to_thread(repo.all_games)
        return _pgn_response("\n\n".join(g.pgn for g in games if g.pgn), "modelmate-all.pgn")

    # ------------------------------------------------------------------ websocket
    @app.websocket("/ws/matches/{match_id}")
    async def ws_match(ws: WebSocket, match_id: str) -> None:
        await ws.accept()
        runner = manager.get(match_id)
        if not runner:
            await ws.send_json({"type": "error", "message": "match not found"})
            await ws.close(code=4404)
            return
        queue = runner.subscribe()
        await ws.send_json({"type": "state", "state": runner.snapshot()})

        async def pump() -> None:
            while True:
                msg = await queue.get()
                await ws.send_json(msg)

        async def listen() -> None:
            while True:
                data = await ws.receive_json()
                if isinstance(data, dict) and data.get("type") == "ping":
                    await ws.send_json({"type": "pong"})

        tasks = [asyncio.create_task(pump()), asyncio.create_task(listen())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except WebSocketDisconnect:
            pass
        finally:
            for t in tasks:
                t.cancel()
            runner.unsubscribe(queue)

    return app


def _pgn_response(text: str, filename: str) -> Response:
    return Response(text, media_type="application/x-chess-pgn",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _game_export_row(g) -> dict:
    return {
        "game_id": g.id, "match_id": g.match_id, "index": g.index, "white": g.white_id, "black": g.black_id,
        "white_label": g.white_label, "black_label": g.black_label, "mode": g.mode, "result": g.result,
        "termination": g.termination, "plies": g.plies, "start_fen": g.start_fen,
        "white_tokens_in": g.white_stats.get("tokens_in"), "white_tokens_out": g.white_stats.get("tokens_out"),
        "black_tokens_in": g.black_stats.get("tokens_in"), "black_tokens_out": g.black_stats.get("tokens_out"),
        "white_cost_usd": g.white_stats.get("cost_usd"), "black_cost_usd": g.black_stats.get("cost_usd"),
        "white_invalid": g.white_stats.get("invalid_attempts"), "black_invalid": g.black_stats.get("invalid_attempts"),
        "started_at": g.started_at.isoformat() if g.started_at else None,
        "ended_at": g.ended_at.isoformat() if g.ended_at else None,
    }


app = create_app()
