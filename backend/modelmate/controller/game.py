"""Authoritative game controller.

Owns the board, alternates turns, sends each agent a fair `MoveRequest`, validates the
returned move, runs clocks, detects game termination, and emits events. It knows nothing
about specific model providers: it only uses the `ChessAgent` interface.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import chess
import chess.pgn

from ..agents.base import AgentError, AgentResponse, ChessAgent, Color, MoveRequest, Usage
from ..evaluator.stockfish_eval import Evaluation, SpectatorEvaluator
from ..logging_setup import get_logger
from ..schemas import MatchConfig

log = get_logger(__name__)

EventSink = Callable[[dict[str, Any]], Awaitable[None]]

PIECE_SYMBOL = {chess.PAWN: "p", chess.KNIGHT: "n", chess.BISHOP: "b", chess.ROOK: "r", chess.QUEEN: "q"}


def color_name(c: chess.Color) -> Color:
    return "white" if c == chess.WHITE else "black"


def resolve_move(board: chess.Board, text: str) -> tuple[chess.Move, str | None]:
    """Turn agent text into a legal move.

    Accepts UCI (the requested format). As a lenient fallback, SAN is accepted and the
    normalisation is reported, so analytics can distinguish it. Raises ValueError with a
    human-readable reason on failure.
    """
    raw = text.strip().strip(".").strip()
    if not raw:
        raise ValueError("empty move")
    candidate = raw.lower().replace("-", "") if len(raw) <= 6 else raw
    try:
        move = chess.Move.from_uci(candidate)
    except (chess.InvalidMoveError, ValueError):
        move = None
    if move is not None:
        if move in board.legal_moves:
            return move, None
        # A pawn reaching the last rank without a promotion letter: not legal as given.
        raise ValueError(f"'{raw}' is not a legal move in this position")
    try:
        move = board.parse_san(raw)
        if move not in board.legal_moves:
            raise chess.IllegalMoveError(f"'{raw}' is not a legal move in this position")
        return move, f"SAN '{raw}' normalised to UCI '{move.uci()}'"
    except (chess.IllegalMoveError, chess.AmbiguousMoveError):
        raise ValueError(f"'{raw}' is not a legal move in this position") from None
    except (chess.InvalidMoveError, ValueError):
        raise ValueError(f"'{raw}' is not valid UCI notation") from None


@dataclass
class Budget:
    """Shared spending tracker across all games of a match/tournament."""

    cap_usd: float | None
    spent_usd: float = 0.0

    def add(self, usd: float) -> None:
        self.spent_usd += usd

    @property
    def exceeded(self) -> bool:
        return self.cap_usd is not None and self.spent_usd >= self.cap_usd


@dataclass
class PlayerRuntime:
    color: Color
    agent: ChessAgent
    clock_ms: float | None
    status: str = "idle"
    usage: Usage = field(default_factory=Usage)
    invalid_attempts: int = 0
    last_commentary: str | None = None
    last_confidence: float | None = None
    latencies: list[float] = field(default_factory=list)
    captured: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        a = self.agent
        return {
            "color": self.color, "agent_kind": a.kind, "label": a.label, "model": a.model,
            "provider": a.provider, "participant_id": a.participant_id, "status": self.status,
            "clock_ms": None if self.clock_ms is None else int(max(0, self.clock_ms)),
            "tokens_in": self.usage.input_tokens, "tokens_out": self.usage.output_tokens,
            "reasoning_tokens": self.usage.reasoning_tokens, "cost_usd": round(self.usage.cost_usd, 6),
            "invalid_attempts": self.invalid_attempts, "last_commentary": self.last_commentary,
            "last_confidence": self.last_confidence,
            "avg_latency_ms": round(sum(self.latencies) / len(self.latencies)) if self.latencies else None,
            "captured": list(self.captured),
        }


@dataclass
class InvalidAttempt:
    ply: int
    color: Color
    attempt: int
    raw: str | None
    reason: str
    kind: str  # "illegal" | "parse" | "timeout" | "api_error"
    at: float = field(default_factory=time.time)


class GameController:
    def __init__(self, *, game_id: str, index: int, config: MatchConfig, white: ChessAgent, black: ChessAgent,
                 evaluator: SpectatorEvaluator | None = None, emit: EventSink | None = None,
                 budget: Budget | None = None):
        self.game_id = game_id
        self.index = index
        self.config = config
        self.start_fen = config.start_fen or chess.STARTING_FEN
        self.board = chess.Board(self.start_fen)
        tc = config.time_control
        initial = tc.initial_seconds * 1000 if tc.initial_seconds else None
        self.players: dict[Color, PlayerRuntime] = {
            "white": PlayerRuntime("white", white, initial),
            "black": PlayerRuntime("black", black, initial),
        }
        self.evaluator = evaluator if (evaluator and config.eval_enabled and evaluator.available) else None
        self._emit = emit
        self.budget = budget or Budget(config.max_cost_usd)
        self.moves: list[dict] = []
        self.evals: list[Evaluation] = []
        self.invalid_log: list[InvalidAttempt] = []
        self.status = "pending"
        self.result = "*"
        self.termination: str | None = None
        self.thinking: Color | None = None
        self.turn_started_at: float | None = None
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.pgn: str | None = None
        self._resume = asyncio.Event()
        self._resume.set()
        self._stop = False
        self._inflight: asyncio.Task | None = None

    # ------------------------------------------------------------------ controls
    def pause(self) -> None:
        if self.status == "running":
            self.status = "paused"
            self._resume.clear()

    def resume(self) -> None:
        if self.status == "paused":
            self.status = "running"
            self._resume.set()

    def stop(self) -> None:
        self._stop = True
        self._resume.set()
        if self._inflight and not self._inflight.done():
            self._inflight.cancel()

    # ------------------------------------------------------------------ state
    @property
    def turn(self) -> Color:
        return color_name(self.board.turn)

    def snapshot(self) -> dict:
        return {
            "game_id": self.game_id, "index": self.index, "status": self.status, "start_fen": self.start_fen,
            "fen": self.board.fen(), "turn": self.turn, "white": self.players["white"].to_dict(),
            "black": self.players["black"].to_dict(), "moves": list(self.moves),
            "evals": [e.to_dict() for e in self.evals], "thinking": self.thinking,
            "turn_started_at": int(self.turn_started_at * 1000) if self.turn_started_at else None,
            "in_check": self.board.is_check(), "result": self.result, "termination": self.termination,
            "pgn": self.pgn, "mode": self.config.mode,
        }

    async def emit(self, event: dict[str, Any]) -> None:
        if self._emit:
            event.setdefault("game_id", self.game_id)
            await self._emit(event)

    # ------------------------------------------------------------------ main loop
    async def run(self) -> dict:
        if self.status == "pending":
            self.status = "running"
        self.started_at = time.time()
        log.info("game_started", game_id=self.game_id, white=self.players["white"].agent.participant_id,
                 black=self.players["black"].agent.participant_id, mode=self.config.mode, fen=self.start_fen)
        await self._evaluate(ply=0)
        await self.emit({"type": "game_started"})
        try:
            while not self._finished():
                await self._resume.wait()
                if self._stop:
                    self._end("*", "stopped")
                    break
                await self._play_turn()
                if not self._finished() and self.config.move_delay_ms and not self._stop:
                    await self._sleep_interruptible(self.config.move_delay_ms / 1000)
        except asyncio.CancelledError:
            self._end("*", "stopped")
        except Exception as e:  # noqa: BLE001 - never leave a game hanging
            log.exception("game_crashed", game_id=self.game_id)
            self._end("*", f"internal_error: {e}")
        self.pgn = self.build_pgn()
        await self.emit({"type": "game_over", "result": self.result, "termination": self.termination})
        log.info("game_over", game_id=self.game_id, result=self.result, termination=self.termination,
                 plies=len(self.moves))
        return self.snapshot()

    def _finished(self) -> bool:
        return self.status == "finished"

    async def _sleep_interruptible(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not self._stop and time.monotonic() < end:
            await asyncio.sleep(min(0.05, end - time.monotonic()))

    def _end(self, result: str, termination: str) -> None:
        if self.status == "finished":
            return
        self.result, self.termination, self.status = result, termination, "finished"
        self.thinking, self.turn_started_at, self.ended_at = None, None, time.time()
        w, b = self.players["white"], self.players["black"]
        outcome = {"1-0": ("won", "lost"), "0-1": ("lost", "won"), "1/2-1/2": ("drew", "drew")}.get(result)
        if outcome:
            w.status, b.status = outcome
        else:
            w.status = b.status = "idle"

    def _forfeit(self, loser: Color, termination: str) -> None:
        self._end("0-1" if loser == "white" else "1-0", termination)

    def _flag(self, loser: Color) -> None:
        """Loss on time, unless the opponent cannot possibly mate (then a draw, per FIDE)."""
        winner_color = chess.BLACK if loser == "white" else chess.WHITE
        if self.board.has_insufficient_material(winner_color):
            self._end("1/2-1/2", "timeout_vs_insufficient_material")
        else:
            self._forfeit(loser, "timeout")

    async def _play_turn(self) -> None:
        color = self.turn
        player = self.players[color]
        tc = self.config.time_control
        errors: list[str] = []
        max_attempts = self.config.max_invalid_attempts
        ply = len(self.moves) + 1
        total_latency = 0.0
        last_kind = "illegal"

        for attempt in range(1, max_attempts + 1):
            await self._resume.wait()
            if self._stop:
                self._end("*", "stopped")
                return
            if self.budget.exceeded:
                self._end("*", "budget_exceeded")
                return
            request = MoveRequest(
                fen=self.board.fen(), color=color,
                move_history_uci=[m["uci"] for m in self.moves], move_history_san=[m["san"] for m in self.moves],
                legal_moves_uci=[m.uci() for m in self.board.legal_moves] if self.config.mode == "assisted" else None,
                remaining_time_ms=None if player.clock_ms is None else int(player.clock_ms),
                increment_ms=int(tc.increment_seconds * 1000), mode=self.config.mode, attempt=attempt,
                max_attempts=max_attempts, previous_errors=list(errors),
                starting_fen=self.config.start_fen,
            )
            timeout = tc.per_move_timeout_seconds
            if player.clock_ms is not None:
                timeout = min(timeout, max(0.0, player.clock_ms / 1000))
            self.thinking, player.status = color, "thinking"
            self.turn_started_at = time.time()
            await self.emit({"type": "thinking", "color": color, "attempt": attempt})
            t0 = time.monotonic()
            response: AgentResponse | None = None
            failure: tuple[str, str] | None = None  # (kind, reason)
            self._inflight = asyncio.ensure_future(player.agent.choose_move(request))
            try:
                response = await asyncio.wait_for(self._inflight, timeout=timeout)
            except TimeoutError:
                failure = ("timeout", f"no response within {timeout:.1f}s")
            except asyncio.CancelledError:
                if self._stop:
                    self._end("*", "stopped")
                    return
                raise
            except AgentError as e:
                player.usage += e.usage
                self.budget.add(e.usage.cost_usd)
                failure = ("api_error", str(e))
                if not e.retryable:
                    max_attempts = attempt  # no point retrying auth/model-not-found errors
            except Exception as e:  # noqa: BLE001 - agent bugs are the agent's fault, not the game's
                failure = ("api_error", f"Agent request failed ({type(e).__name__})")
            finally:
                self._inflight = None
            elapsed_ms = (time.monotonic() - t0) * 1000
            total_latency += elapsed_ms
            self.thinking = None
            self.turn_started_at = None

            if player.clock_ms is not None:
                player.clock_ms -= elapsed_ms
                if player.clock_ms <= 0:
                    player.clock_ms = 0
                    self._flag(color)
                    return

            if response is not None:
                player.usage += response.usage
                self.budget.add(response.usage.cost_usd)
                if response.move is None:
                    failure = ("parse", response.error or "no move in response")
                else:
                    try:
                        move, note = resolve_move(self.board, response.move)
                    except ValueError as e:
                        failure = ("illegal", str(e))
                    else:
                        await self._apply_move(player, move, response, attempt, total_latency, note)
                        return

            assert failure is not None
            last_kind = failure[0]
            player.invalid_attempts += 1
            player.status = "invalid" if failure[0] in ("illegal", "parse") else "error"
            raw = response.raw if response else None
            inv = InvalidAttempt(ply=ply, color=color, attempt=attempt, raw=(raw or "")[:2000] or None,
                                 reason=failure[1], kind=failure[0])
            self.invalid_log.append(inv)
            errors.append(failure[1])
            log.warning("invalid_attempt", game_id=self.game_id, color=color, ply=ply, attempt=attempt,
                        kind=failure[0], reason=failure[1], raw=(raw or "")[:200])
            await self.emit({"type": "invalid_move", "color": color, "attempt": attempt, "raw": inv.raw,
                             "reason": failure[1], "kind": failure[0]})
            if self._stop:
                self._end("*", "stopped")
                return
            if attempt >= max_attempts:
                break

        self._forfeit(color, "agent_error" if last_kind == "api_error" else "forfeit_invalid_moves")

    async def _apply_move(self, player: PlayerRuntime, move: chess.Move, resp: AgentResponse, attempts: int,
                          latency_ms: float, note: str | None) -> None:
        board = self.board
        san = board.san(move)
        if board.is_capture(move):
            victim = board.piece_at(move.to_square)
            symbol = PIECE_SYMBOL[victim.piece_type] if victim else "p"  # en passant
            # Lowercase = black piece captured, uppercase = white piece captured.
            player.captured.append(symbol if player.color == "white" else symbol.upper())
        board.push(move)
        tc = self.config.time_control
        if player.clock_ms is not None:
            player.clock_ms += tc.increment_seconds * 1000
        player.latencies.append(latency_ms)
        player.last_commentary = resp.commentary
        player.last_confidence = resp.confidence
        player.status = "moved"
        record = {
            "ply": len(self.moves) + 1, "color": player.color, "uci": move.uci(), "san": san,
            "fen_after": board.fen(), "commentary": resp.commentary, "confidence": resp.confidence,
            "latency_ms": int(latency_ms), "tokens_in": resp.usage.input_tokens,
            "tokens_out": resp.usage.output_tokens, "cost_usd": round(resp.usage.cost_usd, 6),
            "attempts": attempts, "clock_after_ms": None if player.clock_ms is None else int(player.clock_ms),
            "served_model": resp.served_model, "normalization": note,
        }
        self.moves.append(record)
        self.turn_started_at = None  # clock only runs while an agent call is in flight
        await self.emit({"type": "move", "move": record})
        await self._evaluate(ply=record["ply"], played=move.uci(), mover_white=player.color == "white")

        outcome = board.outcome(claim_draw=True)
        if outcome is not None:
            result = outcome.result()
            self._end(result, outcome.termination.name.lower())
        elif len(self.moves) >= self.config.max_plies:
            self._end("1/2-1/2", "max_plies")
        elif self.budget.exceeded:
            self._end("*", "budget_exceeded")

    async def _evaluate(self, ply: int, played: str | None = None, mover_white: bool = True) -> None:
        if not self.evaluator:
            return
        try:
            ev = await self.evaluator.evaluate(self.board, ply)
        except Exception as e:  # noqa: BLE001 - spectator failure must not affect the game
            log.warning("evaluation_failed", error=str(e))
            return
        if ev is None:
            return
        if played and self.evals and self.evals[-1].ply == ply - 1:
            SpectatorEvaluator.annotate(self.evals[-1], ev, played, mover_white)
            self.moves[-1]["quality"] = ev.quality
            self.moves[-1]["cp_loss"] = ev.cp_loss
        self.evals.append(ev)
        await self.emit({"type": "evaluation", "eval": ev.to_dict()})

    # ------------------------------------------------------------------ export
    def build_pgn(self) -> str:
        game = chess.pgn.Game()
        w, b = self.players["white"].agent, self.players["black"].agent
        h = game.headers
        h["Event"] = "ModelMate Arena"
        h["Site"] = "ModelMate"
        h["Date"] = time.strftime("%Y.%m.%d", time.gmtime(self.started_at or time.time()))
        h["Round"] = str(self.index + 1)
        h["White"] = f"{w.label} ({w.model})" if w.model else w.label
        h["Black"] = f"{b.label} ({b.model})" if b.model else b.label
        h["Result"] = self.result
        h["Termination"] = self.termination or "unterminated"
        h["Mode"] = self.config.mode
        h["GameId"] = self.game_id
        if self.config.time_control.initial_seconds:
            h["TimeControl"] = (f"{int(self.config.time_control.initial_seconds)}"
                                f"+{int(self.config.time_control.increment_seconds)}")
        if self.config.start_fen:
            game.setup(chess.Board(self.config.start_fen))
        evals_by_ply = {e.ply: e for e in self.evals}
        node: chess.pgn.GameNode = game
        replay = chess.Board(self.start_fen)
        for m in self.moves:
            mv = chess.Move.from_uci(m["uci"])
            node = node.add_variation(mv)
            replay.push(mv)
            parts = []
            ev = evals_by_ply.get(m["ply"])
            if ev is not None and ev.depth > 0:
                parts.append(f"[%eval #{ev.mate}]" if ev.mate is not None else f"[%eval {(ev.cp or 0) / 100:.2f}]")
            if m.get("commentary"):
                parts.append(m["commentary"].replace("{", "(").replace("}", ")"))
            if parts:
                node.comment = " ".join(parts)
        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=True)
        return game.accept(exporter)
