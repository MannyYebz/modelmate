"use client";

import { Showcase } from "./Showcase";
import { MatchLobby } from "./MatchLobby";

import { AnimatePresence, motion } from "framer-motion";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Board } from "./Board";
import { MatchControls, MoveNav } from "./Controls";
import { EvalBar } from "./EvalBar";
import { EvalGraph } from "./EvalGraph";
import { Header } from "./Header";
import { MatchConfigDialog } from "./MatchConfigDialog";
import { MoveList } from "./MoveList";
import { PlayerCard } from "./PlayerCard";
import { api, API_URL, matchPgnUrl } from "@/lib/api";
import {
  checkedKingSquare,
  describeResult,
  evalAtPly,
  fenAtPly,
  formatCost,
  formatEval,
  formatScore,
  sideToMove,
  START_FEN,
} from "@/lib/chess";
import { useMatchSocket, type ConnectionStatus } from "@/lib/useMatchSocket";
import { useNow } from "@/lib/useNow";
import type { Color, GameState, MatchState, MatchStatus, PlayerState } from "@/lib/types";

const STATUS_TEXT: Record<MatchStatus, string> = {
  pending: "Starting",
  running: "Live",
  paused: "Paused",
  stopped: "Stopped",
  finished: "Finished",
  error: "Error",
};

function StatusPill({ status, connection }: { status: MatchStatus | null; connection: ConnectionStatus }) {
  const reconnecting = connection === "reconnecting";
  const text = reconnecting ? "Reconnecting" : status ? STATUS_TEXT[status] : "Idle";
  const tone =
    reconnecting || status === "paused"
      ? "text-amber bg-amber-soft"
      : status === "running"
        ? "text-emerald bg-emerald-soft"
        : status === "error"
          ? "text-rose-300 bg-rose-500/10"
          : "text-ink-3 bg-surface-3";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.12em] ${tone}`}>
      <span className="relative flex h-1.5 w-1.5">
        {status === "running" && !reconnecting && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald opacity-60" />
        )}
        <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
      </span>
      {text}
    </span>
  );
}

function MatchHeadline({ match, connection }: { match: MatchState | null; connection: ConnectionStatus }) {
  const game = match?.current ?? null;
  const total = match?.config.num_games ?? 0;
  const entries = match ? Object.entries(match.score) : [];
  return (
    <div className="flex min-w-0 flex-wrap items-center justify-center gap-x-3 gap-y-1 text-[12.5px] sm:gap-x-4 sm:text-[13px]">
      <StatusPill status={match?.status ?? null} connection={connection} />
      {match && game && (
        <span className="text-ink-3 tabular">
          Game <span className="text-ink-2">{game.index + 1}</span> of {total}
        </span>
      )}
      {entries.length > 0 && (
        <span className="flex min-w-0 items-center gap-2 truncate text-ink-3">
          {entries.map(([label, pts], i) => (
            <span key={label} className="flex items-center gap-2">
              {i > 0 && <span className="text-ink-4">—</span>}
              <span className="truncate">{label}</span>
              <span className="font-mono text-ink tabular">{formatScore(pts)}</span>
            </span>
          ))}
        </span>
      )}
    </div>
  );
}

function liveClock(game: GameState | null, color: Color, matchStatus: MatchStatus | null, now: number): number | null {
  if (!game) return null;
  const p = game[color];
  if (p.clock_ms === null) return null;
  const ticking = matchStatus === "running" && game.status === "running" && game.turn === color && game.turn_started_at;
  if (!ticking || !game.turn_started_at || now === 0) return p.clock_ms;
  return Math.max(0, p.clock_ms - Math.max(0, now - game.turn_started_at));
}

function ResultBanner({ game, moreGames, onDismiss }: { game: GameState; moreGames: boolean; onDismiss: () => void }) {
  const { headline, detail } = describeResult(game);
  const score = game.result === "1/2-1/2" ? "½ – ½" : game.result.replace("-", " – ");
  return (
    <motion.div
      className="absolute inset-0 z-20 flex items-center justify-center bg-black/45 backdrop-blur-[1.5px]"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.4 }}
      onClick={onDismiss}
    >
      <motion.div
        className="mx-6 max-w-[380px] rounded-2xl bg-surface-1/95 px-8 py-7 text-center shadow-[0_30px_80px_-20px_rgba(0,0,0,0.9)]"
        initial={{ y: 18, scale: 0.96, opacity: 0 }}
        animate={{ y: 0, scale: 1, opacity: 1 }}
        exit={{ y: 8, opacity: 0 }}
        transition={{ type: "spring", stiffness: 220, damping: 24, delay: 0.15 }}
      >
        <p className="label-caps">{game.termination === "checkmate" ? "Checkmate" : "Game over"}</p>
        <p className="mt-3 font-mono text-[15px] tracking-[0.2em] text-amber tabular">{score}</p>
        <h3 className="mt-2 font-serif text-[30px] leading-[1.1] text-ink sm:text-[34px]">{headline}</h3>
        {detail && <p className="mt-1.5 text-[13.5px] text-ink-3">{detail}</p>}
        <p className="mt-5 text-[11.5px] text-ink-4">
          {moreGames ? "Next game begins shortly · tap to view board" : "Tap to view final position"}
        </p>
      </motion.div>
    </motion.div>
  );
}

function EmptyOverlay({ backendDown, onNew, onRetry }: { backendDown: boolean; onNew: () => void; onRetry: () => void }) {
  return (
    <motion.div
      className="absolute inset-0 z-20 flex items-center justify-center bg-[#111111]/70 backdrop-blur-[2px]"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
    >
      <div className="mx-6 max-w-[360px] text-center">
        <p className="label-caps">{backendDown ? "Backend offline" : "The arena is quiet"}</p>
        <h3 className="mt-3 font-serif text-[30px] leading-[1.1] text-ink sm:text-[36px]">
          {backendDown ? "Waiting for the server" : "Set the pieces in motion"}
        </h3>
        <p className="mt-3 text-[13.5px] leading-relaxed text-ink-3">
          {backendDown ? (
            <>
              Couldn’t reach <span className="font-mono text-ink-2">{API_URL}</span>. Start the backend and retry.
            </>
          ) : (
            "Pick two competitors and watch them play — every move validated, every position evaluated by an independent engine."
          )}
        </p>
        <div className="mt-6 flex justify-center gap-2">
          {backendDown ? (
            <button type="button" onClick={onRetry} className="h-10 rounded-[10px] bg-surface-3 px-5 text-[13px] text-ink hover:bg-surface-4">
              Retry
            </button>
          ) : (
            <button type="button" onClick={onNew} className="h-10 rounded-[10px] bg-ink px-5 text-[13px] font-semibold text-[#151515] hover:bg-white">
              Start a match
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
}

function InfoRow({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-[5px]">
      <span className="text-[12.5px] text-ink-3">{k}</span>
      <span className="truncate font-mono text-[12px] text-ink-2 tabular">{v}</span>
    </div>
  );
}

function MatchInfo({ match, connection }: { match: MatchState | null; connection: ConnectionStatus }) {
  if (!match) {
    return <p className="py-2 text-[13px] text-ink-4">No match configured.</p>;
  }
  const c = match.config;
  const tc = c.time_control;
  const timeText =
    tc.initial_seconds === null ? "Untimed" : `${+(tc.initial_seconds / 60).toFixed(2)}+${tc.increment_seconds}`;
  return (
    <div className="divide-y divide-hairline">
      <div className="pb-2">
        <InfoRow k="Mode" v={c.mode === "assisted" ? "Assisted legality" : "Unassisted"} />
        <InfoRow k="Time control" v={timeText} />
        <InfoRow k="Per-move cap" v={`${tc.per_move_timeout_seconds}s`} />
        <InfoRow k="Invalid limit" v={String(c.max_invalid_attempts)} />
      </div>
      <div className="py-2">
        <InfoRow k="Spectator engine" v={c.eval_enabled ? `Stockfish d${c.eval_depth}` : "Off"} />
        <InfoRow k="Games" v={`${c.num_games}${c.alternate_colors ? " · alternating" : ""}`} />
        <InfoRow k="Seed" v={c.seed === null ? "random" : String(c.seed)} />
      </div>
      <div className="pt-2">
        <InfoRow
          k="Spend"
          v={`${formatCost(match.total_cost_usd)}${c.max_cost_usd !== null ? ` / ${formatCost(c.max_cost_usd)}` : ""}`}
        />
        <InfoRow k="Feed" v={connection === "open" ? "connected" : connection} />
        <InfoRow k="Match" v={match.match_id.slice(0, 8)} />
      </div>
      {match.error && <p className="pt-3 text-[12px] text-rose-300">{match.error}</p>}
    </div>
  );
}

function CommentaryFeed({ game }: { game: GameState | null }) {
  const items = (game?.moves ?? []).filter((m) => m.commentary).slice(-30).reverse();
  if (items.length === 0) return <p className="py-6 text-center text-[13px] text-ink-4">Commentary will appear as models move.</p>;
  return (
    <ol className="space-y-4">
      {items.map((m) => (
        <li key={m.ply} className="flex gap-3">
          <span
            className={`mt-[7px] h-2 w-2 shrink-0 rounded-full ${m.color === "white" ? "bg-board-light" : "bg-black ring-1 ring-white/30"}`}
          />
          <div className="min-w-0">
            <div className="font-mono text-[11.5px] text-ink-3">
              {Math.ceil(m.ply / 2)}
              {m.color === "white" ? "." : "…"} {m.san}
              {m.confidence !== null && <span className="text-ink-4"> · {Math.round(m.confidence * 100)}%</span>}
            </div>
            <p className="mt-0.5 font-serif text-[14.5px] italic leading-snug text-ink-2">“{m.commentary}”</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

type MobileTab = "moves" | "eval" | "commentary" | "match";

export function Arena() {
  const [matchId, setMatchId] = useState<string | null>(null);
  const [initial, setInitial] = useState<MatchState | null>(null);
  const [backendDown, setBackendDown] = useState(false);
  const [probeNonce, setProbeNonce] = useState(0);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [orientation, setOrientation] = useState<"white" | "black">("white");
  const [viewPly, setViewPly] = useState<number | null>(null);
  const [dismissedResult, setDismissedResult] = useState<string | null>(null);
  const [tab, setTab] = useState<MobileTab>("moves");
  const [showShowcase, setShowShowcase] = useState(true);

  // On load: attach to the active match, else show the most recent one (read-only replay).
  useEffect(() => {
    let cancelled = false;
    const latest = async (): Promise<MatchState | null> => {
      const shared = new URLSearchParams(window.location.search).get("match");
      if (shared) return api.getMatch(shared);
      const active = await api.active();
      if (active) return active;
      const list = await api.listMatches().catch(() => []);
      if (list.length === 0) return null;
      const newest = list.reduce((a, m) => (m.created_at > a.created_at ? m : a));
      return api.getMatch(newest.match_id).catch(() => null);
    };
    latest()
      .then((s) => {
        if (cancelled) return;
        setBackendDown(false);
        if (s) {
          setInitial(s);
          setMatchId(s.match_id);
        }
      })
      .catch(() => !cancelled && setBackendDown(true));
    return () => {
      cancelled = true;
    };
  }, [probeNonce]);

  const { state: match, connection, lastInvalid, lastError } = useMatchSocket(matchId, initial);
  const game = match?.current ?? null;
  const maxPly = game?.moves.length ?? 0;

  // Return to live view when a new game starts.
  const [trackedGame, setTrackedGame] = useState<string | null>(null);
  if ((game?.game_id ?? null) !== trackedGame) {
    setTrackedGame(game?.game_id ?? null);
    setViewPly(null);
  }

  const live = viewPly === null || viewPly >= maxPly;
  const shownPly = live ? maxPly : viewPly;
  const fen = game ? fenAtPly(game, shownPly) : START_FEN;
  const shownMove = game && shownPly > 0 ? game.moves[shownPly - 1] : null;
  const checkSquare = useMemo(() => checkedKingSquare(fen), [fen]);
  const shownEval = game ? evalAtPly(game.evals, shownPly) : null;
  const evalEnabled = match?.config.eval_enabled ?? true;

  const ticking = match?.status === "running" && game?.status === "running";
  const now = useNow(Boolean(ticking) || Boolean(lastInvalid), 100);
  const whiteClock = liveClock(game, "white", match?.status ?? null, now);
  const blackClock = liveClock(game, "black", match?.status ?? null, now);
  const invalidCue = lastInvalid && now - lastInvalid.at < 4500 ? lastInvalid : null;
  const maxInvalid = match?.config.max_invalid_attempts ?? 3;

  const goTo = useCallback((ply: number) => setViewPly(ply), []);
  const goLive = useCallback(() => setViewPly(null), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      if (dialogOpen) return;
      if (e.key === "ArrowLeft") setViewPly((v) => Math.max(0, (v ?? maxPly) - 1));
      else if (e.key === "ArrowRight") setViewPly((v) => (v === null || v + 1 >= maxPly ? null : v + 1));
      else if (e.key === "Home") setViewPly(0);
      else if (e.key === "End") setViewPly(null);
      else if (e.key === "f") setOrientation((o) => (o === "white" ? "black" : "white"));
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [maxPly, dialogOpen]);

  const act = async (fn: () => Promise<MatchState>) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const onCreated = (s: MatchState) => {
    setBackendDown(false);
    setInitial(s);
    setMatchId(s.match_id);
    setViewPly(null);
    setDismissedResult(null);
  };

  const onReset = async () => {
    if (match?.can_control && (match.status === "running" || match.status === "paused" || match.status === "pending")) {
      await act(() => api.stop(match.match_id));
    }
    setMatchId(null);
    setInitial(null);
    setViewPly(null);
  };

  const gameOver = game && (game.status === "finished" || game.status === "aborted") && game.result !== "*";
  const showResult = Boolean(gameOver && live && dismissedResult !== game?.game_id);
  const moreGames = Boolean(match && game && match.status === "running" && game.index + 1 < match.config.num_games);

  const white: PlayerState | null = game?.white ?? null;
  const black: PlayerState | null = game?.black ?? null;
  const thinking = live ? (game?.thinking ?? null) : null;
  const turn = game ? (live ? game.turn : sideToMove(fen)) : null;

  const cardProps = (color: Color) => ({
    player: color === "white" ? white : black,
    opponent: color === "white" ? black : white,
    color,
    clockMs: color === "white" ? whiteClock : blackClock,
    isTurn: Boolean(game && game.status === "running" && live && turn === color),
    thinking: thinking === color,
    maxInvalid,
    invalidCue,
  });
  const topColor: Color = orientation === "white" ? "black" : "white";
  const bottomColor: Color = orientation === "white" ? "white" : "black";

  const boardEl = (
    <Board
      fen={fen}
      orientation={orientation}
      lastMoveUci={shownMove?.uci ?? null}
      checkSquare={checkSquare}
      animate
    >
      <AnimatePresence>
        {!match && <EmptyOverlay key="empty" backendDown={backendDown} onNew={() => setDialogOpen(true)} onRetry={() => setProbeNonce((n) => n + 1)} />}
        {showResult && game && (
          <ResultBanner key={`r-${game.game_id}`} game={game} moreGames={moreGames} onDismiss={() => setDismissedResult(game.game_id)} />
        )}
      </AnimatePresence>
    </Board>
  );

  const evalLabel = evalEnabled ? formatEval(shownEval) : "off";

  return (
    <div className="min-h-svh">
      <Header active="arena">
        <MatchHeadline match={match} connection={connection} />
      </Header>

      <section className="mx-auto max-w-[1480px] px-6 py-6">
        <p className="label-caps">An engineering project by Emmanuel</p>
        <h1 className="mt-2 font-serif text-3xl sm:text-4xl">A chessboard for testing AI.</h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-ink-3">
          Watch language models compete with validated moves, independent Stockfish analysis, and reproducible metrics.
          Built with FastAPI, Next.js, WebSockets, and SQLite. Try free bots or bring your own API key.
        </p>
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
          <button type="button" onClick={() => setDialogOpen(true)} className="rounded-lg bg-ink px-4 py-2 text-canvas">Start a private match</button>
          <button type="button" onClick={() => setShowShowcase(!showShowcase)} className="text-amber">
            {showShowcase ? "Hide showcase" : "Watch showcase"}
          </button>
          <a href="https://github.com/MannyYebz/modelmate" target="_blank" rel="noreferrer" className="text-ink-3">Code & architecture ↗</a>
        </div>
        <p className="mt-3 text-xs text-ink-4">Free demo: live startup may take a minute. History resets on server restarts. API charges belong to the key owner.</p>
      </section>
      {showShowcase && <Showcase />}
      <MatchLobby onSelect={onCreated} />
      {lastError && <p role="alert" className="px-6 text-sm text-rose-300">{lastError}</p>}
      {match && (
        <section className="mx-auto flex max-w-[1480px] flex-wrap items-center gap-4 px-6 py-3 text-sm">
          <span>{match.public ? "Public · anyone can watch" : "Private · only this browser"}</span>
          {match.can_control && (
            <button type="button" disabled={busy} className="text-amber"
              onClick={() => {
                if (!match.public && !window.confirm("Make this match, its moves, commentary and results visible to everyone? Downloaded copies cannot be recalled.")) return;
                void act(() => api.visibility(match.match_id, !match.public));
              }}>{match.public ? "Make private" : "Make public"}</button>
          )}
          {match.public && <button type="button" className="text-amber" onClick={async () => {
            try {
              await navigator.clipboard.writeText(`${window.location.origin}/?match=${match.match_id}`);
              setActionError("Public match link copied.");
            } catch { setActionError("Could not copy the link. Please allow clipboard access."); }
          }}>Copy public link</button>}
          {!match.can_control && <span className="text-ink-3">Spectator mode · controls belong to the owner</span>}
        </section>
      )}

      <main className="mx-auto grid max-w-[1480px] grid-cols-1 gap-4 px-3 pb-10 pt-2 sm:px-6 lg:grid-cols-[minmax(270px,310px)_minmax(0,1fr)_minmax(290px,340px)] lg:gap-6 lg:pt-4">
        {/* Left — White */}
        <aside className="hidden flex-col gap-4 lg:flex">
          <PlayerCard {...cardProps("white")} />
          <div className="card p-5">
            <h3 className="label-caps mb-2">Experiment</h3>
            <MatchInfo match={match} connection={connection} />
          </div>
        </aside>

        {/* Center — Board */}
        <section className="flex min-w-0 flex-col items-center gap-3 lg:gap-4">
          <div className="w-full lg:hidden">
            <PlayerCard {...cardProps(topColor)} compact />
          </div>

          <div className="w-full lg:w-auto">
            <div className="mb-2 flex items-center gap-2 lg:hidden">
              <div className="flex-1">
                <EvalBar evaluation={shownEval} orientation={orientation} enabled={evalEnabled} direction="horizontal" />
              </div>
              <span className="w-11 text-right font-mono text-[11px] text-ink-3 tabular">{evalLabel}</span>
            </div>
            <div className="flex items-stretch gap-3">
              <div className="hidden lg:block">
                <EvalBar evaluation={shownEval} orientation={orientation} enabled={evalEnabled} />
              </div>
              <div className="w-full lg:w-[min(calc(min(100vw,1480px)-790px),calc(100svh-190px))] lg:min-w-[400px]">
                {boardEl}
              </div>
            </div>
          </div>

          <div className="w-full lg:hidden">
            <PlayerCard {...cardProps(bottomColor)} compact />
          </div>

          <div className="flex w-full flex-col items-center justify-between gap-x-3 gap-y-2 sm:flex-row sm:flex-wrap lg:pl-[36px]">
            <MatchControls
              status={match?.can_control ? match.status : null}
              busy={busy}
              onNew={() => setDialogOpen(true)}
              onPause={() => match && act(() => api.pause(match.match_id))}
              onResume={() => match && act(() => api.resume(match.match_id))}
              onStop={() => match && act(() => api.stop(match.match_id))}
              onReset={onReset}
            />
            <MoveNav
              ply={shownPly}
              maxPly={maxPly}
              live={live}
              onGo={goTo}
              onLive={goLive}
              onFlip={() => setOrientation((o) => (o === "white" ? "black" : "white"))}
              pgnUrl={match ? matchPgnUrl(match.match_id) : null}
            />
          </div>
          {actionError && <p className="w-full text-center text-[12px] text-rose-300">{actionError}</p>}

          {/* Mobile tabs */}
          <div className="card w-full p-1.5 lg:hidden">
            <div className="grid grid-cols-4 gap-1 rounded-[10px] bg-surface-2 p-1">
              {(
                [
                  ["moves", "Moves"],
                  ["eval", "Eval"],
                  ["commentary", "Commentary"],
                  ["match", "Match"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setTab(k)}
                  className={`relative rounded-[7px] py-1.5 text-[12.5px] transition-colors ${tab === k ? "text-ink" : "text-ink-3"}`}
                >
                  {tab === k && (
                    <motion.span layoutId="tab-bg" className="absolute inset-0 rounded-[7px] bg-surface-4" transition={{ type: "spring", stiffness: 400, damping: 34 }} />
                  )}
                  <span className="relative">{label}</span>
                </button>
              ))}
            </div>
            <div className="px-2.5 pb-2.5 pt-3">
              {tab === "moves" && (
                <MoveList
                  moves={game?.moves ?? []}
                  evals={game?.evals ?? []}
                  activePly={shownPly}
                  live={live}
                  onSelect={goTo}
                  startsWithBlack={game ? sideToMove(game.start_fen) === "black" : false}
                  maxHeightClass="max-h-[320px]"
                />
              )}
              {tab === "eval" && (
                <EvalGraph evals={game?.evals ?? []} moves={game?.moves ?? []} activePly={shownPly} enabled={evalEnabled} onSelect={goTo} height={160} />
              )}
              {tab === "commentary" && <CommentaryFeed game={game} />}
              {tab === "match" && <MatchInfo match={match} connection={connection} />}
            </div>
          </div>
        </section>

        {/* Right — Black, moves, eval */}
        <aside className="hidden min-w-0 flex-col gap-4 lg:sticky lg:top-20 lg:flex lg:h-[calc(100svh-96px)] lg:min-h-[640px]">
          <PlayerCard {...cardProps("black")} />
          <div className="card flex min-h-[150px] flex-1 flex-col p-4">
            <div className="mb-2 flex items-baseline justify-between px-1">
              <h3 className="label-caps">Moves</h3>
              <span className="font-mono text-[11px] text-ink-4 tabular">{maxPly} ply</span>
            </div>
            <MoveList
              moves={game?.moves ?? []}
              evals={game?.evals ?? []}
              activePly={shownPly}
              live={live}
              onSelect={goTo}
              startsWithBlack={game ? sideToMove(game.start_fen) === "black" : false}
              maxHeightClass="min-h-0 flex-1"
            />
          </div>
          <div className="card p-4">
            <div className="mb-2 flex items-baseline justify-between px-1">
              <h3 className="label-caps">Evaluation</h3>
              <span className="font-mono text-[11px] text-ink-3 tabular">
                {evalLabel}
                {evalEnabled && shownEval && <span className="text-ink-4"> · d{shownEval.depth}</span>}
              </span>
            </div>
            <EvalGraph evals={game?.evals ?? []} moves={game?.moves ?? []} activePly={shownPly} enabled={evalEnabled} onSelect={goTo} height={104} />
          </div>
        </aside>
      </main>

      <MatchConfigDialog open={dialogOpen} onClose={() => setDialogOpen(false)} onCreated={onCreated} />
    </div>
  );
}
