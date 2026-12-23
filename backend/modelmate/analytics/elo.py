"""Elo estimation from game results with bootstrap uncertainty.

Method (see docs/METRICS.md): maximum-likelihood Bradley-Terry ratings on the Elo scale
(400 * log10), fitted with minorise-maximise updates, a weak prior of one virtual draw
against a 1500-rated anchor for every player (keeps ratings finite for perfect scores),
and mean rating centred at 1500. 95% intervals come from a nonparametric bootstrap over games.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

GameResult = tuple[str, str, float]  # (white_id, black_id, white_score in {0, 0.5, 1})

MIN_GAMES_FOR_ELO = 10


def fit_ratings(games: Sequence[GameResult], iterations: int = 200) -> dict[str, float]:
    games = [game for game in games if game[0] != game[1]]
    players = sorted({p for g in games for p in g[:2]})
    if not players:
        return {}
    strength = {p: 1.0 for p in players}
    wins = {p: 0.5 for p in players}  # prior: half a point vs anchor
    pairs: list[tuple[str, str]] = []
    for w, b, score in games:
        wins[w] += score
        wins[b] += 1 - score
        pairs.append((w, b))
    for _ in range(iterations):
        new = {}
        for p in players:
            denom = 1.0 / (strength[p] + 1.0)  # prior game vs anchor of strength 1
            for w, b in pairs:
                if p == w:
                    denom += 1.0 / (strength[w] + strength[b])
                elif p == b:
                    denom += 1.0 / (strength[w] + strength[b])
            new[p] = wins[p] / denom if denom > 0 else strength[p]
        strength = new
    ratings = {p: 400 * math.log10(max(strength[p], 1e-9)) for p in players}
    mean = sum(ratings.values()) / len(ratings)
    return {p: 1500 + r - mean for p, r in ratings.items()}


def elo_with_uncertainty(games: Sequence[GameResult], samples: int = 200, seed: int = 0) -> dict[str, dict]:
    """Return {player: {elo, ci_low, ci_high, games}}; elo is None below MIN_GAMES_FOR_ELO."""
    counts: dict[str, int] = {participant: 0 for game in games for participant in game[:2]}
    games = [game for game in games if game[0] != game[1]]
    for w, b, _ in games:
        counts[w] = counts.get(w, 0) + 1
        counts[b] = counts.get(b, 0) + 1
    if not games:
        return {p: {"elo": None, "ci_low": None, "ci_high": None, "games": n} for p, n in counts.items()}
    point = fit_ratings(games)
    rng = random.Random(seed)
    boot: dict[str, list[float]] = {p: [] for p in point}
    for _ in range(samples):
        sample = [games[rng.randrange(len(games))] for _ in games]
        r = fit_ratings(sample, iterations=100)
        for p, v in r.items():
            boot[p].append(v)
    out = {}
    for p, n in counts.items():
        if n < MIN_GAMES_FOR_ELO:
            out[p] = {"elo": None, "ci_low": None, "ci_high": None, "games": n}
            continue
        vals = sorted(boot[p])
        lo = vals[int(0.025 * (len(vals) - 1))] if vals else None
        hi = vals[int(0.975 * (len(vals) - 1))] if vals else None
        out[p] = {"elo": round(point[p]), "ci_low": round(lo) if lo is not None else None,
                  "ci_high": round(hi) if hi is not None else None, "games": n}
    return out
