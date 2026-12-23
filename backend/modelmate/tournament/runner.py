"""Tournament orchestration built on `MatchRunner`.

Formats:
- best-of-N match between two participants (`round_robin` with two participants)
- round-robin: every pair of participants plays `games_per_pairing` games
- paired openings: each listed opening is played twice per pairing with colors swapped
"""

from __future__ import annotations

import asyncio
import itertools
import random
import uuid

from pydantic import BaseModel, Field

from ..logging_setup import get_logger
from ..manager import MatchRunner
from ..persistence.repository import Repository
from ..schemas import AgentSpec, MatchConfig
from .openings import OPENINGS

log = get_logger(__name__)


class TournamentConfig(BaseModel):
    name: str = "ModelMate Tournament"
    participants: list[AgentSpec] = Field(min_length=2)
    games_per_pairing: int = Field(default=2, ge=1, le=100)
    openings: list[str] = Field(default_factory=list, description="Opening names from OPENINGS, or FENs")
    randomize_first_color: bool = True
    base: MatchConfig = Field(default_factory=MatchConfig)
    max_cost_usd: float | None = None
    seed: int | None = None


def _resolve_opening(o: str) -> str:
    return OPENINGS.get(o, o)


def schedule(cfg: TournamentConfig) -> list[tuple[int, int, str | None, int]]:
    """Return (white_idx, black_idx_first, start_fen, num_games) jobs. Colors alternate within each job."""
    rng = random.Random(cfg.seed)
    jobs = []
    for a, b in itertools.combinations(range(len(cfg.participants)), 2):
        if cfg.randomize_first_color and rng.random() < 0.5:
            a, b = b, a
        if cfg.openings:
            jobs.extend((a, b, _resolve_opening(o), 2) for o in cfg.openings)  # paired: both colors
        else:
            jobs.append((a, b, cfg.base.start_fen, cfg.games_per_pairing))
    return jobs


async def run_tournament(cfg: TournamentConfig, repo: Repository | None) -> dict:
    tid = str(uuid.uuid4())
    spent = 0.0
    standings: dict[str, float] = {}
    results = []
    for i, (a, b, fen, n) in enumerate(schedule(cfg)):
        remaining = None if cfg.max_cost_usd is None else max(0.0, cfg.max_cost_usd - spent)
        if remaining is not None and remaining <= 0:
            log.warning("tournament_budget_exhausted", tournament_id=tid)
            break
        caps = [cap for cap in (cfg.base.max_cost_usd, remaining) if cap is not None]
        match_cfg = cfg.base.model_copy(update={
            "white": cfg.participants[a], "black": cfg.participants[b], "num_games": n,
            "alternate_colors": True, "start_fen": fen, "max_cost_usd": min(caps) if caps else None,
            "seed": None if cfg.seed is None else cfg.seed + i,
        })
        runner = MatchRunner(match_cfg, repo, tournament_id=tid)
        runner.start()
        snap = await runner.task
        spent += snap["total_cost_usd"]
        for label, pts in snap["score"].items():
            standings[label] = standings.get(label, 0.0) + pts
        results.append({"match_id": snap["match_id"], "games": snap["games"], "score": snap["score"]})
        log.info("tournament_match_done", tournament_id=tid, n=i + 1, score=snap["score"])
    return {"tournament_id": tid, "name": cfg.name, "standings": dict(sorted(standings.items(), key=lambda kv: -kv[1])),
            "matches": results, "total_cost_usd": round(spent, 6)}


def main() -> None:  # pragma: no cover - CLI
    import argparse
    import json

    from ..config import get_settings
    from ..logging_setup import configure_logging
    from ..persistence import init_db

    p = argparse.ArgumentParser(description="Run a ModelMate tournament")
    p.add_argument("config", help="Path to a tournament JSON file (see examples/)")
    args = p.parse_args()
    s = get_settings()
    configure_logging(s.log_level, s.log_json)
    with open(args.config, encoding="utf-8") as f:
        cfg = TournamentConfig.model_validate(json.load(f))
    out = asyncio.run(run_tournament(cfg, Repository(init_db(s.database_url))))
    print(json.dumps({k: v for k, v in out.items() if k != "matches"}, indent=2))
