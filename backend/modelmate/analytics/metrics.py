"""Aggregate analytics over stored games. Definitions are documented in docs/METRICS.md."""

from __future__ import annotations

from collections import defaultdict
from statistics import mean

from ..persistence.models import GameRow
from .elo import elo_with_uncertainty

QUALITIES = ["best", "excellent", "good", "inaccuracy", "mistake", "blunder"]


def _score(result: str, color: str) -> float | None:
    if result == "1-0":
        return 1.0 if color == "white" else 0.0
    if result == "0-1":
        return 0.0 if color == "white" else 1.0
    if result == "1/2-1/2":
        return 0.5
    return None  # unfinished / aborted games are excluded from results


def participant_stats(games: list[GameRow]) -> list[dict]:
    acc: dict[str, dict] = defaultdict(lambda: {
        "games": 0, "wins": 0, "losses": 0, "draws": 0, "aborted": 0,
        "white": {"games": 0, "wins": 0, "draws": 0, "losses": 0},
        "black": {"games": 0, "wins": 0, "draws": 0, "losses": 0},
        "cp_losses": [], "accuracies": [], "qualities": defaultdict(int), "moves": 0, "invalid": 0,
        "latencies": [], "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "checkmate_wins": 0,
        "opponents": defaultdict(lambda: {"wins": 0, "losses": 0, "draws": 0}), "label": None, "model": None,
        "kind": None,
    })
    for g in games:
        for color, pid, opp, agent, stats in (("white", g.white_id, g.black_id, g.white_agent, g.white_stats),
                                              ("black", g.black_id, g.white_id, g.black_agent, g.black_stats)):
            a = acc[pid]
            a["label"], a["model"], a["kind"] = agent.get("label"), agent.get("model"), agent.get("kind")
            s = _score(g.result, color)
            a["tokens_in"] += stats.get("tokens_in", 0)
            a["tokens_out"] += stats.get("tokens_out", 0)
            a["cost_usd"] += stats.get("cost_usd", 0.0)
            own = [m for m in g.moves if m.color == color]
            a["moves"] += len(own)
            a["latencies"].extend(m.latency_ms for m in own)
            for m in own:
                if m.cp_loss is not None:
                    a["cp_losses"].append(m.cp_loss)
                if m.accuracy is not None:
                    a["accuracies"].append(m.accuracy)
                if m.quality:
                    a["qualities"][m.quality] += 1
            a["invalid"] += sum(1 for i in g.invalid_attempts if i.color == color)
            if s is None:
                a["aborted"] += 1
                continue
            a["games"] += 1
            a[color]["games"] += 1
            key = "wins" if s == 1 else "losses" if s == 0 else "draws"
            a[key] += 1
            a[color][key] += 1
            a["opponents"][opp][key] += 1
            if s == 1 and g.termination == "checkmate":
                a["checkmate_wins"] += 1

    finished = [(g.white_id, g.black_id, _score(g.result, "white")) for g in games
                if _score(g.result, "white") is not None]
    elo = elo_with_uncertainty(finished) if finished else {}
    rows = []
    for pid, a in acc.items():
        n = a["games"]
        attempts = a["moves"] + a["invalid"]
        rows.append({
            "participant_id": pid, "label": a["label"], "model": a["model"], "kind": a["kind"],
            "games": n, "wins": a["wins"], "losses": a["losses"], "draws": a["draws"], "aborted": a["aborted"],
            "score": a["wins"] + 0.5 * a["draws"],
            "win_rate": round(a["wins"] / n, 4) if n else None,
            "win_rate_white": round(a["white"]["wins"] / a["white"]["games"], 4) if a["white"]["games"] else None,
            "win_rate_black": round(a["black"]["wins"] / a["black"]["games"], 4) if a["black"]["games"] else None,
            "games_white": a["white"]["games"], "games_black": a["black"]["games"],
            "avg_cp_loss": round(mean(a["cp_losses"]), 1) if a["cp_losses"] else None,
            "approx_accuracy": round(mean(a["accuracies"]), 1) if a["accuracies"] else None,
            "move_quality": {q: a["qualities"].get(q, 0) for q in QUALITIES},
            "moves": a["moves"], "invalid_attempts": a["invalid"],
            "illegal_rate": round(a["invalid"] / attempts, 4) if attempts else None,
            "avg_latency_ms": round(mean(a["latencies"])) if a["latencies"] else None,
            "tokens_in": a["tokens_in"], "tokens_out": a["tokens_out"], "cost_usd": round(a["cost_usd"], 4),
            "checkmate_win_rate": round(a["checkmate_wins"] / n, 4) if n else None,
            "vs": {k: dict(v) for k, v in a["opponents"].items()},
            "elo": elo.get(pid, {}).get("elo"), "elo_ci_low": elo.get(pid, {}).get("ci_low"),
            "elo_ci_high": elo.get(pid, {}).get("ci_high"),
        })
    rows.sort(key=lambda r: (r["elo"] or 0, r["score"]), reverse=True)
    return rows


def _end_ts(g: GameRow) -> float:
    return g.ended_at.timestamp() if g.ended_at else 0.0


def summary(games: list[GameRow]) -> dict:
    finished = [g for g in games if g.result in ("1-0", "0-1", "1/2-1/2")]
    terminations: dict[str, int] = defaultdict(int)
    for g in games:
        terminations[g.termination or "unknown"] += 1
    return {
        "total_games": len(games), "finished_games": len(finished),
        "white_wins": sum(g.result == "1-0" for g in finished), "black_wins": sum(g.result == "0-1" for g in finished),
        "draws": sum(g.result == "1/2-1/2" for g in finished),
        "checkmate_rate": round(sum(g.termination == "checkmate" for g in finished) / len(finished), 4)
        if finished else None,
        "avg_plies": round(mean(g.plies for g in finished), 1) if finished else None,
        "terminations": dict(terminations),
        "total_cost_usd": round(sum(g.white_stats.get("cost_usd", 0) + g.black_stats.get("cost_usd", 0)
                                    for g in games), 4),
        "recent": [{"game_id": g.id, "white": g.white_label, "black": g.black_label, "result": g.result,
                    "termination": g.termination, "plies": g.plies, "mode": g.mode,
                    "ended_at": int(g.ended_at.timestamp() * 1000) if g.ended_at else None}
                   for g in sorted(games, key=_end_ts, reverse=True)[:25]],
    }
