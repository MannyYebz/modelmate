/**
 * Presentation helpers for chess data. The backend is authoritative for all game
 * state; chess.js is used here only to derive cosmetic details (e.g. check square
 * when browsing history).
 */
import { Chess } from "chess.js";
import type { Color, EvalRecord, GameState, MoveQuality, PlayerState } from "./types";

export const PIECE_VALUES: Record<string, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
const PIECE_ORDER = ["q", "r", "b", "n", "p"];
/** Filled glyphs; colour is applied with CSS so both sides read cleanly on dark surfaces. */
export const PIECE_GLYPH: Record<string, string> = { k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟" };

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export function sortCaptured(captured: string[]): string[] {
  return [...captured].sort(
    (a, b) => PIECE_ORDER.indexOf(a.toLowerCase()) - PIECE_ORDER.indexOf(b.toLowerCase()),
  );
}

export function materialOf(captured: string[]): number {
  return captured.reduce((sum, p) => sum + (PIECE_VALUES[p.toLowerCase()] ?? 0), 0);
}

/** Material lead of `player` over `opponent` based on captured pieces (positive = ahead). */
export function materialDiff(player: PlayerState, opponent: PlayerState): number {
  return materialOf(player.captured) - materialOf(opponent.captured);
}

/** FEN of the position after `ply` half-moves (0 = start). */
export function fenAtPly(game: GameState, ply: number): string {
  if (ply <= 0) return game.start_fen;
  return game.moves[ply - 1]?.fen_after ?? game.fen;
}

/** Square of the king of the side to move if it is in check, else null. */
export function checkedKingSquare(fen: string): string | null {
  try {
    const c = new Chess(fen);
    if (!c.inCheck()) return null;
    const turn = c.turn();
    for (const row of c.board()) {
      for (const sq of row) {
        if (sq && sq.type === "k" && sq.color === turn) return sq.square;
      }
    }
  } catch {
    /* malformed FEN — ignore */
  }
  return null;
}

export function sideToMove(fen: string): Color {
  return fen.split(" ")[1] === "b" ? "black" : "white";
}

/** Eval in effect at `ply`: exact match, else the latest earlier one. */
export function evalAtPly(evals: EvalRecord[], ply: number): EvalRecord | null {
  let best: EvalRecord | null = null;
  for (const e of evals) {
    if (e.ply <= ply && (!best || e.ply > best.ply)) best = e;
  }
  return best;
}

export function formatEval(e: EvalRecord | null): string {
  if (!e) return "–";
  if (e.mate !== null && e.mate !== undefined) {
    if (e.mate === 0) return "#";
    return `${e.mate > 0 ? "" : "−"}M${Math.abs(e.mate)}`;
  }
  if (e.cp === null) return "–";
  // The contract clamps mate scores to ±2000 cp; a clamped score with no mate distance is a finished mate.
  if (Math.abs(e.cp) >= 2000) return "#";
  const v = e.cp / 100;
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}`;
}

/** White's share of the eval bar, 0..1, using a logistic curve like most broadcasts. */
export function whiteShare(e: EvalRecord | null): number {
  if (!e) return 0.5;
  if (e.mate !== null && e.mate !== undefined) return e.mate > 0 ? 1 : e.mate < 0 ? 0 : 0.5;
  if (e.cp === null) return 0.5;
  if (Math.abs(e.cp) >= 2000) return e.cp > 0 ? 1 : 0;
  const s = 1 / (1 + Math.exp(-0.004 * e.cp));
  return Math.min(0.97, Math.max(0.03, s));
}

export function evalCpForGraph(e: EvalRecord): number | null {
  if (e.mate !== null && e.mate !== undefined) return e.mate > 0 ? 1000 : e.mate < 0 ? -1000 : 0;
  if (e.cp === null) return null;
  return Math.max(-1000, Math.min(1000, e.cp));
}

export const QUALITY_META: Record<
  Exclude<MoveQuality, null>,
  { glyph: string; label: string; className: string }
> = {
  best: { glyph: "", label: "Best move", className: "text-emerald-300/80" },
  excellent: { glyph: "", label: "Excellent", className: "text-emerald-300/70" },
  good: { glyph: "", label: "Good", className: "text-ink-3" },
  book: { glyph: "", label: "Book", className: "text-ink-3" },
  inaccuracy: { glyph: "?!", label: "Inaccuracy", className: "text-amber-300/90" },
  mistake: { glyph: "?", label: "Mistake", className: "text-orange-400/90" },
  blunder: { glyph: "??", label: "Blunder", className: "text-rose-400/90" },
};

export function formatClock(ms: number | null): string {
  if (ms === null) return "∞";
  const clamped = Math.max(0, ms);
  const totalSec = clamped / 1000;
  if (totalSec < 10) return `0:0${totalSec.toFixed(1)}`;
  const s = Math.floor(totalSec);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const mm = h > 0 ? String(m).padStart(2, "0") : String(m);
  return `${h > 0 ? `${h}:` : ""}${mm}:${String(sec).padStart(2, "0")}`;
}

export const TERMINATION_TEXT: Record<string, string> = {
  checkmate: "by checkmate",
  stalemate: "by stalemate",
  insufficient_material: "by insufficient material",
  threefold_repetition: "by threefold repetition",
  fivefold_repetition: "by fivefold repetition",
  fifty_moves: "by the fifty-move rule",
  seventyfive_moves: "by the 75-move rule",
  timeout: "on time",
  forfeit_invalid_moves: "by forfeit — too many invalid moves",
  agent_error: "after an agent error",
  budget_exceeded: "— spending cap reached",
  stopped: "— stopped by operator",
};

export function describeResult(game: GameState): { headline: string; detail: string } {
  const term = game.termination
    ? (TERMINATION_TEXT[game.termination] ?? game.termination.replace(/_/g, " "))
    : "";
  if (game.result === "1-0") return { headline: `${game.white.label} wins`, detail: term };
  if (game.result === "0-1") return { headline: `${game.black.label} wins`, detail: term };
  if (game.result === "1/2-1/2") return { headline: "Draw", detail: term };
  return { headline: "Game ended", detail: term };
}

export function formatCost(usd: number): string {
  if (usd === 0) return "$0.00";
  if (usd < 0.01) return `$${usd.toFixed(4)}`;
  return `$${usd.toFixed(2)}`;
}

export function formatTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  if (n >= 10_000) return `${(n / 1000).toFixed(1)}k`;
  return n.toLocaleString("en-US");
}

export function formatScore(n: number): string {
  if (Number.isInteger(n)) return String(n);
  const whole = Math.floor(n);
  return `${whole === 0 ? "" : whole}½`;
}
