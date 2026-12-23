"""Match orchestration: runs a series of games, alternates colors, enforces the shared
budget, persists results, and fans events out to WebSocket subscribers."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

from .agents.base import ChessAgent
from .agents.registry import create_agent
from .config import Settings
from .controller.game import Budget, GameController
from .evaluator.stockfish_eval import SpectatorEvaluator
from .logging_setup import get_logger
from .persistence.repository import Repository
from .schemas import AgentSpec, MatchConfig
from .tracking import log_game_to_mlflow

log = get_logger(__name__)


def _build_agent(spec: AgentSpec, seed: int | None, settings: Settings | None = None) -> ChessAgent:
    return create_agent(spec.kind, model=spec.model, label=spec.label, reasoning_effort=spec.reasoning_effort,
                        max_output_tokens=spec.max_output_tokens, options=spec.options, seed=seed, settings=settings)


class MatchRunner:
    def __init__(self, config: MatchConfig, repo: Repository | None, match_id: str | None = None,
                 tournament_id: str | None = None, settings: Settings | None = None):
        self.match_id = match_id or str(uuid.uuid4())
        self.config = config
        self.repo = repo
        self.tournament_id = tournament_id
        self.created_at = time.time()
        self.status = "pending"
        self.error: str | None = None
        self.budget = Budget(config.max_cost_usd)
        seed = config.seed
        self.agent_a = _build_agent(config.white, seed, settings)
        self.agent_b = _build_agent(config.black, None if seed is None else seed + 1, settings)
        if self.agent_a.label == self.agent_b.label:
            self.agent_a.label += " A"
            self.agent_b.label += " B"
        self.score: dict[str, float] = {self.agent_a.label: 0.0, self.agent_b.label: 0.0}
        self.games: list[dict] = []
        self.current: GameController | None = None
        self.evaluator = SpectatorEvaluator(depth=config.eval_depth) if config.eval_enabled else None
        self._subscribers: set[asyncio.Queue] = set()
        self._stop = False
        self._paused = False
        self.task: asyncio.Task | None = None
        self._lifetime_seconds = 900 if settings and settings.public_demo else None
        self._deadline: asyncio.TimerHandle | None = None

    # ------------------------------------------------------------- pub/sub
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=1000)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def _publish(self, msg: dict) -> None:
        for q in list(self._subscribers):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:  # slow consumer: drop oldest, keep latest state
                try:
                    q.get_nowait()
                    q.put_nowait(msg)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass

    async def _on_event(self, event: dict[str, Any]) -> None:
        self._publish(event)
        self._publish({"type": "state", "state": self.snapshot()})

    # ------------------------------------------------------------- state
    def snapshot(self) -> dict:
        return {
            "match_id": self.match_id, "status": self.status, "config": self.config.model_dump(mode="json"),
            "current": self.current.snapshot() if self.current else None, "games": list(self.games),
            "score": dict(self.score), "total_cost_usd": round(self.budget.spent_usd, 6),
            "created_at": int(self.created_at * 1000), "error": self.error,
        }

    # ------------------------------------------------------------- controls
    def pause(self) -> None:
        if self.status == "running":
            self._paused = True
            self.status = "paused"
            if self.current:
                self.current.pause()
            self._publish({"type": "state", "state": self.snapshot()})

    def resume(self) -> None:
        if self.status == "paused":
            self._paused = False
            self.status = "running"
            if self.current:
                self.current.resume()
            self._publish({"type": "state", "state": self.snapshot()})

    def stop(self) -> None:
        self._stop = True
        if self.current:
            self.current.stop()
        if self.status in ("pending", "paused", "running"):
            self.status = "stopped"
        self._publish({"type": "state", "state": self.snapshot()})

    def start(self) -> asyncio.Task:
        self.status = "running"
        if self.repo:
            self.repo.create_match(self.match_id, self.config.model_dump(mode="json"), self.tournament_id)
        self.task = asyncio.create_task(self.run(), name=f"match-{self.match_id}")
        if self._lifetime_seconds:
            self._deadline = asyncio.get_running_loop().call_later(self._lifetime_seconds, self.stop)
        return self.task

    # ------------------------------------------------------------- main
    def colors_for_game(self, index: int) -> tuple[ChessAgent, ChessAgent]:
        if self.config.alternate_colors and index % 2 == 1:
            return self.agent_b, self.agent_a
        return self.agent_a, self.agent_b

    async def run(self) -> dict:
        try:
            for i in range(self.config.num_games):
                if self._stop or self.budget.exceeded:
                    break
                white, black = self.colors_for_game(i)
                game = GameController(game_id=str(uuid.uuid4()), index=i, config=self.config, white=white,
                                      black=black, evaluator=self.evaluator, emit=self._on_event,
                                      budget=self.budget)
                self.current = game
                if self._paused:
                    game.status = "running"
                    game.pause()
                snap = await game.run()
                self._record(snap, white, black)
                await self._persist(snap, game)
                await self._on_event({"type": "state_saved"})
            if self.status in ("running", "paused"):
                self.status = "finished"
        except Exception as e:  # noqa: BLE001
            log.error("match_failed", match_id=self.match_id, error_type=type(e).__name__)
            self.status, self.error = "error", "Match failed; please try again."
        finally:
            if self._deadline:
                self._deadline.cancel()
            await self._close()
            if self.repo:
                await asyncio.to_thread(self.repo.update_match, self.match_id, self.status, self.budget.spent_usd)
            self._publish({"type": "match_over", "match_id": self.match_id, "score": dict(self.score)})
            self._publish({"type": "state", "state": self.snapshot()})
        return self.snapshot()

    def _record(self, snap: dict, white: ChessAgent, black: ChessAgent) -> None:
        r = snap["result"]
        if r == "1-0":
            self.score[white.label] += 1
        elif r == "0-1":
            self.score[black.label] += 1
        elif r == "1/2-1/2":
            self.score[white.label] += 0.5
            self.score[black.label] += 0.5
        self.games.append({"game_id": snap["game_id"], "index": snap["index"], "white_label": white.label,
                           "black_label": black.label, "result": r, "termination": snap["termination"],
                           "plies": len(snap["moves"])})

    async def _persist(self, snap: dict, game: GameController) -> None:
        if self.repo:
            try:
                await asyncio.to_thread(self.repo.save_game, self.match_id, snap, game)
            except Exception:  # noqa: BLE001
                log.exception("persist_failed", game_id=snap["game_id"])
        await asyncio.to_thread(log_game_to_mlflow, snap, self.config.model_dump(mode="json"), self.match_id)

    async def _close(self) -> None:
        for a in (self.agent_a, self.agent_b):
            try:
                await a.close()
            except Exception:  # noqa: BLE001
                pass
        if self.evaluator:
            await self.evaluator.close()


class MatchManager:
    """Registry of live matches held in memory (completed data lives in the database)."""

    def __init__(self, repo: Repository | None):
        self.repo = repo
        self.matches: dict[str, MatchRunner] = {}
        self.active_id: str | None = None
        self.active_by_owner: dict[str, str] = {}

    def create(self, config: MatchConfig, owner: str | None = None,
               settings: Settings | None = None) -> MatchRunner:
        runner = (MatchRunner(config, self.repo) if settings is None
                  else MatchRunner(config, self.repo, settings=settings))
        runner.start()
        # One live match at a time keeps API spend and engine load predictable.
        active_id = self.active_by_owner.get(owner) if owner else self.active_id
        if active_id and (active := self.matches.get(active_id)) and active.status in ("running", "paused"):
            active.stop()
        self.matches[runner.match_id] = runner
        self.active_id = runner.match_id
        if owner:
            self.active_by_owner[owner] = runner.match_id
        return runner

    def get(self, match_id: str) -> MatchRunner | None:
        return self.matches.get(match_id)

    def active(self) -> MatchRunner | None:
        return self.matches.get(self.active_id) if self.active_id else None

    async def shutdown(self) -> None:
        for m in self.matches.values():
            m.stop()
        tasks = [m.task for m in self.matches.values() if m.task and not m.task.done()]
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=5)
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
