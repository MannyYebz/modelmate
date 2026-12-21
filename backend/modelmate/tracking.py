"""Optional MLflow experiment tracking. A no-op unless MLFLOW_TRACKING_URI is set and mlflow is installed."""

from __future__ import annotations

from .config import get_settings
from .logging_setup import get_logger

log = get_logger(__name__)


def log_game_to_mlflow(snapshot: dict, config: dict, match_id: str) -> None:
    s = get_settings()
    if not s.mlflow_tracking_uri:
        return
    try:
        import mlflow
    except ImportError:
        log.warning("mlflow_not_installed", hint="uv sync --extra mlflow")
        return
    try:
        mlflow.set_tracking_uri(s.mlflow_tracking_uri)
        mlflow.set_experiment(s.mlflow_experiment)
        w, b = snapshot["white"], snapshot["black"]
        with mlflow.start_run(run_name=f"{w['label']} vs {b['label']} #{snapshot['index'] + 1}"):
            mlflow.set_tags({"match_id": match_id, "game_id": snapshot["game_id"], "result": snapshot["result"],
                             "termination": snapshot["termination"] or ""})
            mlflow.log_params({
                "white": w["participant_id"], "black": b["participant_id"], "mode": config["mode"],
                "eval_depth": config["eval_depth"], "max_invalid_attempts": config["max_invalid_attempts"],
                "start_fen": snapshot["start_fen"], "time_control": str(config["time_control"]),
                "seed": config.get("seed"),
            })
            score = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}.get(snapshot["result"])
            metrics = {"plies": len(snapshot["moves"])}
            if score is not None:
                metrics["white_score"] = score
            for side, p in (("white", w), ("black", b)):
                metrics[f"{side}_tokens_in"] = p["tokens_in"]
                metrics[f"{side}_tokens_out"] = p["tokens_out"]
                metrics[f"{side}_cost_usd"] = p["cost_usd"]
                metrics[f"{side}_invalid_attempts"] = p["invalid_attempts"]
                losses = [m["cp_loss"] for m in snapshot["moves"]
                          if m["color"] == side and m.get("cp_loss") is not None]
                if losses:
                    metrics[f"{side}_avg_cp_loss"] = sum(losses) / len(losses)
            mlflow.log_metrics(metrics)
            if snapshot.get("pgn"):
                mlflow.log_text(snapshot["pgn"], "game.pgn")
    except Exception as e:  # noqa: BLE001 - tracking must never break a game
        log.warning("mlflow_logging_failed", error=str(e))
