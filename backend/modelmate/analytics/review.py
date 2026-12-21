"""Post-game review: key moments and per-side summaries from stored evaluations."""

from __future__ import annotations

from statistics import mean

from ..evaluator.quality import score_to_cp
from ..persistence.models import GameRow


def game_review(game: GameRow, top_n: int = 5) -> dict:
    moves = list(game.moves)
    sides = {}
    for color in ("white", "black"):
        own = [m for m in moves if m.color == color]
        losses = [m.cp_loss for m in own if m.cp_loss is not None]
        accs = [m.accuracy for m in own if m.accuracy is not None]
        counts: dict[str, int] = {}
        for m in own:
            if m.quality:
                counts[m.quality] = counts.get(m.quality, 0) + 1
        sides[color] = {
            "moves": len(own), "avg_cp_loss": round(mean(losses), 1) if losses else None,
            "approx_accuracy": round(mean(accs), 1) if accs else None, "quality_counts": counts,
            "avg_latency_ms": round(mean(m.latency_ms for m in own)) if own else None,
            "invalid_attempts": sum(1 for i in game.invalid_attempts if i.color == color),
        }
    key = sorted((m for m in moves if m.cp_loss is not None), key=lambda m: m.cp_loss or 0, reverse=True)[:top_n]
    key_moments = [{
        "ply": m.ply, "color": m.color, "san": m.san, "uci": m.uci, "cp_loss": m.cp_loss, "quality": m.quality,
        "engine_preferred": m.best_move_before, "eval_after": score_to_cp(m.eval_cp, m.eval_mate),
        "commentary": m.commentary,
    } for m in sorted(key, key=lambda m: m.ply)]
    return {"game_id": game.id, "result": game.result, "termination": game.termination,
            "white": game.white_label, "black": game.black_label, "sides": sides, "key_moments": key_moments,
            "eval_series": [{"ply": m.ply, "cp": score_to_cp(m.eval_cp, m.eval_mate)} for m in moves
                            if m.eval_cp is not None or m.eval_mate is not None]}
