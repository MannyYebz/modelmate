"""Persistence operations used by the match manager, analytics and exports."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .models import GameRow, InvalidAttemptRow, MatchAccessRow, MatchRow, MoveRow


def _ts(t: float | None) -> datetime | None:
    return datetime.fromtimestamp(t, UTC) if t else None


class Repository:
    def __init__(self, factory: sessionmaker[Session]):
        self._factory = factory

    def session(self) -> Session:
        return self._factory()

    def claim_match(self, match_id: str, owner: str) -> None:
        with self.session() as session, session.begin():
            session.add(MatchAccessRow(match_id=match_id, owner=owner, public=False))

    def access(self, match_id: str) -> MatchAccessRow | None:
        with self.session() as session:
            return session.get(MatchAccessRow, match_id)

    def visible_ids(self, owner: str | None, public_only: bool = False) -> set[str]:
        with self.session() as session:
            query = select(MatchAccessRow)
            if public_only or not owner:
                query = query.where(MatchAccessRow.public.is_(True))
            else:
                query = query.where((MatchAccessRow.owner == owner) | MatchAccessRow.public.is_(True))
            return {row.match_id for row in session.scalars(query)}

    def set_public(self, match_id: str, public: bool) -> None:
        with self.session() as session, session.begin():
            row = session.get(MatchAccessRow, match_id)
            if row:
                row.public = public

    # ---------------------------------------------------------------- matches
    def create_match(self, match_id: str, config: dict, tournament_id: str | None = None) -> None:
        with self.session() as s, s.begin():
            s.add(MatchRow(id=match_id, status="running", config=config, tournament_id=tournament_id))

    def update_match(self, match_id: str, status: str, total_cost_usd: float) -> None:
        with self.session() as s, s.begin():
            row = s.get(MatchRow, match_id)
            if row:
                row.status, row.total_cost_usd = status, total_cost_usd

    def list_matches(self, limit: int = 50, visible_ids: set[str] | None = None) -> list[dict]:
        with self.session() as s:
            query = select(MatchRow)
            if visible_ids is not None:
                query = query.where(MatchRow.id.in_(visible_ids))
            rows = s.scalars(query.options(selectinload(MatchRow.games))
                             .order_by(MatchRow.created_at.desc()).limit(limit)).all()
            return [{"match_id": r.id, "status": r.status, "created_at": int(r.created_at.timestamp() * 1000),
                     "white_label": r.config.get("white", {}).get("label") or r.config.get("white", {}).get("kind"),
                     "black_label": r.config.get("black", {}).get("label") or r.config.get("black", {}).get("kind"),
                     "games": len(r.games), "total_cost_usd": r.total_cost_usd} for r in rows]

    # ---------------------------------------------------------------- games
    def save_game(self, match_id: str, snap: dict, controller) -> None:  # controller: GameController
        evals = {e.ply: e for e in controller.evals}
        w, b = controller.players["white"], controller.players["black"]
        with self.session() as s, s.begin():
            row = GameRow(
                id=snap["game_id"], match_id=match_id, index=snap["index"],
                white_id=w.agent.participant_id, black_id=b.agent.participant_id,
                white_label=w.agent.label, black_label=b.agent.label,
                white_agent=w.agent.describe(), black_agent=b.agent.describe(), mode=controller.config.mode,
                start_fen=snap["start_fen"], result=snap["result"], termination=snap["termination"],
                plies=len(snap["moves"]), pgn=snap["pgn"], config=controller.config.model_dump(mode="json"),
                white_stats=snap["white"], black_stats=snap["black"],
                started_at=_ts(controller.started_at), ended_at=_ts(controller.ended_at),
            )
            for m in snap["moves"]:
                ev = evals.get(m["ply"])
                prev = evals.get(m["ply"] - 1)
                row.moves.append(MoveRow(
                    ply=m["ply"], color=m["color"], uci=m["uci"], san=m["san"], fen_after=m["fen_after"],
                    commentary=m["commentary"], confidence=m["confidence"], latency_ms=m["latency_ms"],
                    tokens_in=m["tokens_in"], tokens_out=m["tokens_out"], cost_usd=m["cost_usd"],
                    attempts=m["attempts"], served_model=m["served_model"],
                    eval_cp=ev.cp if ev else None, eval_mate=ev.mate if ev else None,
                    best_move_before=prev.best_move_uci if prev else None,
                    cp_loss=ev.cp_loss if ev else None, quality=ev.quality if ev else None,
                    accuracy=ev.accuracy if ev else None))
            for inv in controller.invalid_log:
                row.invalid_attempts.append(InvalidAttemptRow(
                    participant_id=controller.players[inv.color].agent.participant_id, ply=inv.ply,
                    color=inv.color, attempt=inv.attempt, kind=inv.kind, reason=inv.reason, raw=inv.raw))
            s.add(row)

    def get_game(self, game_id: str) -> GameRow | None:
        with self.session() as s:
            return s.scalars(select(GameRow).where(GameRow.id == game_id)
                             .options(selectinload(GameRow.moves), selectinload(GameRow.invalid_attempts))).first()

    def games_for_match(self, match_id: str) -> list[GameRow]:
        with self.session() as s:
            return list(s.scalars(select(GameRow).where(GameRow.match_id == match_id).order_by(GameRow.index)))

    def all_games(self) -> list[GameRow]:
        with self.session() as s:
            return list(s.scalars(select(GameRow).options(selectinload(GameRow.moves),
                                                          selectinload(GameRow.invalid_attempts))
                                  .order_by(GameRow.started_at)))
