"""Identical game instructions for every language model, plus robust response parsing."""

from __future__ import annotations

import json
import re

from .base import AgentResponse, MoveRequest

SYSTEM_PROMPT = """You are playing a game of chess as a competitor in a controlled benchmark.

Rules of engagement:
- You have no tools, engines, databases or internet access. Decide using your own understanding.
- Reply with ONE JSON object and nothing else, with exactly these fields:
  {"move": "<move in UCI notation, e.g. e2e4, g1f3, e7e8q>",
   "commentary": "<one or two sentences: a concise public explanation of the move>",
   "confidence": <number from 0 to 1>}
- UCI notation is the from-square followed by the to-square, plus a promotion piece letter
  (q, r, b, n) when promoting. Castling is the king's move, e.g. e1g1.
- The commentary is shown to spectators. Keep it short. Do not include private
  step-by-step reasoning.
- An illegal or unparseable move counts as an invalid attempt. Too many invalid attempts
  forfeit the game."""

MOVE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "move": {"type": "string", "description": "Move in UCI notation, e.g. e2e4 or e7e8q"},
        "commentary": {"type": "string", "description": "Concise public explanation of the move"},
        "confidence": {"type": "number", "description": "Confidence from 0 to 1"},
    },
    "required": ["move", "commentary", "confidence"],
    "additionalProperties": False,
}


def _format_history(req: MoveRequest) -> str:
    if not req.move_history_san:
        return "(no moves yet)"
    # Number the moves from the starting position's side-to-move.
    first_black = bool(req.starting_fen) and req.starting_fen.split()[1] == "b"
    start_no = int(req.starting_fen.split()[5]) if req.starting_fen else 1
    parts: list[str] = []
    num = start_no
    idx = 0
    sans = req.move_history_san
    if first_black:
        parts.append(f"{num}... {sans[0]}")
        idx, num = 1, num + 1
    while idx < len(sans):
        pair = f"{num}. {sans[idx]}"
        if idx + 1 < len(sans):
            pair += f" {sans[idx + 1]}"
        parts.append(pair)
        idx, num = idx + 2, num + 1
    return " ".join(parts)


def build_user_prompt(req: MoveRequest) -> str:
    lines = [
        f"You are playing {req.color.upper()}. It is your move.",
        f"Current position (FEN): {req.fen}",
    ]
    if req.starting_fen:
        lines.append(f"Game started from FEN: {req.starting_fen}")
    lines.append(f"Move history (SAN): {_format_history(req)}")
    lines.append(f"Move history (UCI): {' '.join(req.move_history_uci) or '(none)'}")
    if req.remaining_time_ms is not None:
        lines.append(
            f"Your remaining clock: {req.remaining_time_ms / 1000:.1f}s"
            + (f" (+{req.increment_ms / 1000:.0f}s per move)" if req.increment_ms else "")
        )
    if req.legal_moves_uci is not None:
        lines.append(f"Legal moves (UCI): {' '.join(req.legal_moves_uci)}")
    else:
        lines.append("Legal moves are not provided. Determine a legal move from the position yourself.")
    if req.previous_errors:
        lines.append(
            f"Attempt {req.attempt} of {req.max_attempts}. Your previous response(s) this turn were rejected:"
        )
        lines.extend(f"- {e}" for e in req.previous_errors)
    lines.append("Respond with the JSON object only.")
    return "\n".join(lines)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_UCI = re.compile(r"\b([a-h][1-8][a-h][1-8][qrbn]?)\b")


def parse_move_response(text: str | None) -> AgentResponse:
    """Parse a model's text into an AgentResponse. Never raises; sets `error` on failure."""
    if not text or not text.strip():
        return AgentResponse(move=None, raw=text, error="empty response")
    candidate = text.strip()
    m = _FENCE.search(candidate)
    if m:
        candidate = m.group(1).strip()
    data = None
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        start, end = candidate.find("{"), candidate.rfind("}")
        if start != -1 and end > start:
            try:
                data = json.loads(candidate[start : end + 1])
            except json.JSONDecodeError:
                data = None
    if not isinstance(data, dict):
        return AgentResponse(move=None, raw=text, error="response was not a JSON object")
    move = data.get("move")
    if not isinstance(move, str) or not move.strip():
        return AgentResponse(move=None, raw=text, error="JSON object missing string field 'move'")
    commentary = data.get("commentary")
    commentary = str(commentary).strip()[:500] if commentary is not None else None
    conf = data.get("confidence")
    try:
        confidence = max(0.0, min(1.0, float(conf))) if conf is not None else None
    except (TypeError, ValueError):
        confidence = None
    return AgentResponse(move=move.strip(), commentary=commentary, confidence=confidence, raw=text)
