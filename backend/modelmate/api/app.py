"""FastAPI application: REST controls, WebSocket live feed, analytics and exports."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from .. import __version__
from ..agents.registry import list_agents
from ..analytics.metrics import participant_stats, summary
from ..analytics.review import game_review
from ..config import get_settings
from ..logging_setup import configure_logging, get_logger
from ..manager import MatchManager, MatchRunner
from ..persistence import Repository, init_db
from ..schemas import MatchConfig
from .access import MatchRequest, VisibilityRequest, match_settings, owner_id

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

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()
        ]})

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        if settings.public_demo and request.method == "POST":
            size = 0
            chunks = []
            async for chunk in request.stream():
                size += len(chunk)
                if size > 16384:
                    return JSONResponse(status_code=413, content={"detail": "Request too large"})
                chunks.append(chunk)
            request._body = b"".join(chunks)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def owner(request: Request) -> str | None:
        return owner_id(request.headers.get("x-modelmate-session"))

    def authorize(match_id: str, identity: str | None, control: bool = False):
        access = repo.access(match_id)
        if not access or (access.owner != identity and (control or not access.public)):
            raise HTTPException(404, "match not found")
        return access

    def snapshot(runner: MatchRunner, identity: str | None) -> dict:
        access = authorize(runner.match_id, identity)
        return runner.snapshot() | {"public": access.public, "can_control": access.owner == identity}

    async def visible_games(request: Request):
        visible = repo.visible_ids(owner(request))
        return [game for game in await asyncio.to_thread(repo.all_games) if game.match_id in visible]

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
        result = list_agents(settings)
        if settings.public_demo:
            for agent in result:
                if agent["paid"]:
                    agent.update(available=True, unavailable_reason=None, requires_key=True)
                if agent["kind"] == "llamacpp":
                    agent.update(available=False, unavailable_reason="Local endpoints disabled on public demo")
        return result

    @app.get("/api/config/defaults")
    async def defaults() -> dict:
        cfg = MatchConfig(max_cost_usd=settings.default_max_cost_usd)
        if settings.public_demo:
            cfg.eval_depth = 8
            cfg.max_plies = 200
            cfg.time_control.per_move_timeout_seconds = 60
        return cfg.model_dump(mode="json")

    # ------------------------------------------------------------------ matches
    @app.post("/api/matches")
    async def create_match(body: MatchRequest, request: Request) -> dict:
        identity = owner(request)
        if not identity:
            raise HTTPException(401, "A browser session is required")
        config, scoped = match_settings(body, settings)
        if settings.public_demo:
            if len(manager.matches) >= settings.demo_max_matches:
                raise HTTPException(429, "Demo history is full; please try after the next server restart")
            live = [runner for runner in manager.matches.values()
                    if runner.task and not runner.task.done()]
            if len(live) >= settings.demo_max_live_matches:
                raise HTTPException(429, "The demo is busy. Please wait for a match to finish")
            if any(repo.access(runner.match_id).owner == identity for runner in live):
                raise HTTPException(429, "Finish or stop your current match first")
        try:
            runner = manager.create(config, owner=identity, settings=scoped)
            repo.claim_match(runner.match_id, identity)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        await asyncio.sleep(0)
        return snapshot(runner, identity)

    @app.get("/api/matches")
    async def list_matches(request: Request, public_only: bool = False) -> list[dict]:
        visible = repo.visible_ids(owner(request), public_only)
        rows = await asyncio.to_thread(repo.list_matches, visible_ids=visible)
        return [row | {"public": repo.access(row["match_id"]).public,
                       "can_control": repo.access(row["match_id"]).owner == owner(request)} for row in rows]

    @app.get("/api/matches/active")
    async def active_match(request: Request) -> dict:
        runner = manager.get(manager.active_by_owner.get(owner(request)))
        if not runner:
            raise HTTPException(404, "no active match")
        return snapshot(runner, owner(request))

    @app.get("/api/matches/{match_id}")
    async def get_match(match_id: str, request: Request) -> dict:
        authorize(match_id, owner(request))
        return snapshot(_get(match_id), owner(request))

    @app.post("/api/matches/{match_id}/visibility")
    async def visibility(match_id: str, body: VisibilityRequest, request: Request) -> dict:
        authorize(match_id, owner(request), control=True)
        runner = _get(match_id)
        repo.set_public(match_id, body.public)
        runner._publish({"type": "state", "state": runner.snapshot()})
        return snapshot(runner, owner(request))

    @app.post("/api/matches/{match_id}/pause")
    async def pause(match_id: str, request: Request) -> dict:
        authorize(match_id, owner(request), control=True)
        r = _get(match_id)
        r.pause()
        return snapshot(r, owner(request))

    @app.post("/api/matches/{match_id}/resume")
    async def resume(match_id: str, request: Request) -> dict:
        authorize(match_id, owner(request), control=True)
        r = _get(match_id)
        r.resume()
        return snapshot(r, owner(request))

    @app.post("/api/matches/{match_id}/stop")
    async def stop(match_id: str, request: Request) -> dict:
        authorize(match_id, owner(request), control=True)
        r = _get(match_id)
        r.stop()
        return snapshot(r, owner(request))

    @app.get("/api/matches/{match_id}/pgn", response_class=PlainTextResponse)
    async def match_pgn(match_id: str, request: Request) -> Response:
        authorize(match_id, owner(request))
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
    async def game_pgn(game_id: str, request: Request) -> Response:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if row and row.pgn:
            authorize(row.match_id, owner(request))
            return _pgn_response(row.pgn, f"modelmate-{game_id[:8]}.pgn")
        for runner in manager.matches.values():
            if runner.current and runner.current.game_id == game_id:
                authorize(runner.match_id, owner(request))
                return _pgn_response(runner.current.build_pgn(), f"modelmate-{game_id[:8]}.pgn")
        raise HTTPException(404, "game not found")

    @app.get("/api/games/{game_id}")
    async def game_detail(game_id: str, request: Request) -> dict:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if not row:
            raise HTTPException(404, "game not found")
        authorize(row.match_id, owner(request))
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
    async def review(game_id: str, request: Request) -> dict:
        row = await asyncio.to_thread(repo.get_game, game_id)
        if not row:
            raise HTTPException(404, "game not found")
        authorize(row.match_id, owner(request))
        return game_review(row)

    # ------------------------------------------------------------------ analytics
    @app.get("/api/analytics/leaderboard")
    async def leaderboard(request: Request) -> dict:
        games = await visible_games(request)
        return {"rows": participant_stats(games)}

    @app.get("/api/analytics/summary")
    async def analytics_summary(request: Request) -> dict:
        games = await visible_games(request)
        return summary(games)

    @app.get("/api/export/games.json")
    async def export_json(request: Request) -> Response:
        games = await visible_games(request)
        data = [_game_export_row(g) | {"pgn": g.pgn, "config": g.config} for g in games]
        return Response(json.dumps(data, indent=2, default=str), media_type="application/json",
                        headers={"Content-Disposition": "attachment; filename=modelmate-games.json"})

    @app.get("/api/export/games.csv")
    async def export_csv(request: Request) -> Response:
        games = await visible_games(request)
        rows = [_game_export_row(g) for g in games]
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=modelmate-games.csv"})

    @app.get("/api/export/games.pgn", response_class=PlainTextResponse)
    async def export_pgn(request: Request) -> Response:
        games = await visible_games(request)
        return _pgn_response("\n\n".join(g.pgn for g in games if g.pgn), "modelmate-all.pgn")

    # ------------------------------------------------------------------ websocket
    @app.websocket("/ws/matches/{match_id}")
    async def ws_match(ws: WebSocket, match_id: str) -> None:
        origin = ws.headers.get("origin")
        if origin and origin not in settings.cors_origin_list:
            await ws.close(code=4403)
            return
        await ws.accept()
        try:
            auth = await asyncio.wait_for(ws.receive_json(), timeout=5)
            identity = owner_id(auth.get("token")) if isinstance(auth, dict) else None
            authorize(match_id, identity)
        except (HTTPException, TimeoutError, ValueError, WebSocketDisconnect):
            await ws.close(code=4404)
            return
        runner = manager.get(match_id)
        if not runner:
            await ws.send_json({"type": "error", "message": "match not found"})
            await ws.close(code=4404)
            return
        queue = runner.subscribe()
        await ws.send_json({"type": "state", "state": snapshot(runner, identity)})

        async def pump() -> None:
            while True:
                msg = await queue.get()
                try:
                    authorize(match_id, identity)
                except HTTPException:
                    await ws.close(code=4404)
                    return
                if msg.get("type") == "state":
                    msg = {"type": "state", "state": snapshot(runner, identity)}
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
            await asyncio.gather(*tasks, return_exceptions=True)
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
