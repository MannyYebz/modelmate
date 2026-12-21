"""Move-quality metrics derived from spectator engine evaluations.

All formulas are documented in docs/METRICS.md. These are *approximations* in the style of
open-source tools (Lichess); they are not Chess.com's proprietary accuracy score.
"""

from __future__ import annotations

import math

EVAL_CLAMP_CP = 1000  # evaluations are clamped to +-1000cp for loss/accuracy purposes
MATE_CP = 2000  # display value for forced mates


def score_to_cp(cp: int | None, mate: int | None) -> int:
    """White-POV centipawn value, mapping mate scores to +-MATE_CP."""
    if mate is not None:
        return MATE_CP if mate > 0 else -MATE_CP
    return cp or 0


def clamp(cp: int) -> int:
    return max(-EVAL_CLAMP_CP, min(EVAL_CLAMP_CP, cp))


def centipawn_loss(before_white_cp: int, after_white_cp: int, mover_is_white: bool) -> int:
    """Loss for the mover = eval drop from the mover's point of view, clamped, never negative."""
    sign = 1 if mover_is_white else -1
    before = clamp(before_white_cp) * sign
    after = clamp(after_white_cp) * sign
    return max(0, before - after)


def win_percent(white_cp: int) -> float:
    """Lichess win-probability model: 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)."""
    cp = clamp(white_cp)
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(before_white_cp: int, after_white_cp: int, mover_is_white: bool) -> float:
    """Lichess-style per-move accuracy from the mover's win% drop (0..100)."""
    wb = win_percent(before_white_cp)
    wa = win_percent(after_white_cp)
    if not mover_is_white:
        wb, wa = 100 - wb, 100 - wa
    drop = max(0.0, wb - wa)
    acc = 103.1668 * math.exp(-0.04354 * drop) - 3.1669
    return max(0.0, min(100.0, acc))


def classify(cp_loss: int, played_best: bool) -> str:
    """Bucket a move by centipawn loss. Thresholds are documented in docs/METRICS.md."""
    if played_best:
        return "best"
    if cp_loss <= 10:
        return "excellent"
    if cp_loss <= 50:
        return "good"
    if cp_loss <= 100:
        return "inaccuracy"
    if cp_loss <= 300:
        return "mistake"
    return "blunder"
