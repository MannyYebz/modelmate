"""SQLAlchemy ORM models. Every game stores its full experimental configuration."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class MatchRow(Base):
    __tablename__ = "matches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    status: Mapped[str] = mapped_column(String(16))
    config: Mapped[dict] = mapped_column(JSON)
    total_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    tournament_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    games: Mapped[list[GameRow]] = relationship(back_populates="match", cascade="all, delete-orphan")


class MatchAccessRow(Base):
    __tablename__ = "match_access"
    match_id: Mapped[str] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    owner: Mapped[str] = mapped_column(String(64), index=True)
    public: Mapped[bool] = mapped_column(default=False)


class GameRow(Base):
    __tablename__ = "games"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    match_id: Mapped[str] = mapped_column(ForeignKey("matches.id"), index=True)
    index: Mapped[int] = mapped_column(Integer)
    white_id: Mapped[str] = mapped_column(String(128), index=True)  # participant_id
    black_id: Mapped[str] = mapped_column(String(128), index=True)
    white_label: Mapped[str] = mapped_column(String(128))
    black_label: Mapped[str] = mapped_column(String(128))
    white_agent: Mapped[dict] = mapped_column(JSON)
    black_agent: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(16))
    start_fen: Mapped[str] = mapped_column(String(100))
    result: Mapped[str] = mapped_column(String(8))
    termination: Mapped[str | None] = mapped_column(String(64), nullable=True)
    plies: Mapped[int] = mapped_column(Integer, default=0)
    pgn: Mapped[str | None] = mapped_column(Text, nullable=True)
    config: Mapped[dict] = mapped_column(JSON)  # full experimental configuration
    white_stats: Mapped[dict] = mapped_column(JSON)
    black_stats: Mapped[dict] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    match: Mapped[MatchRow] = relationship(back_populates="games")
    moves: Mapped[list[MoveRow]] = relationship(back_populates="game", cascade="all, delete-orphan",
                                                order_by="MoveRow.ply")
    invalid_attempts: Mapped[list[InvalidAttemptRow]] = relationship(cascade="all, delete-orphan")


class MoveRow(Base):
    __tablename__ = "moves"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    ply: Mapped[int] = mapped_column(Integer)
    color: Mapped[str] = mapped_column(String(5))
    uci: Mapped[str] = mapped_column(String(6))
    san: Mapped[str] = mapped_column(String(10))
    fen_after: Mapped[str] = mapped_column(String(100))
    commentary: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    served_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    eval_cp: Mapped[int | None] = mapped_column(Integer, nullable=True)  # white POV after move
    eval_mate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    best_move_before: Mapped[str | None] = mapped_column(String(6), nullable=True)
    cp_loss: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quality: Mapped[str | None] = mapped_column(String(16), nullable=True)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    game: Mapped[GameRow] = relationship(back_populates="moves")


class InvalidAttemptRow(Base):
    __tablename__ = "invalid_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    participant_id: Mapped[str] = mapped_column(String(128), index=True)
    ply: Mapped[int] = mapped_column(Integer)
    color: Mapped[str] = mapped_column(String(5))
    attempt: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
