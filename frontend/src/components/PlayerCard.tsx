"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CapturedPieces } from "./CapturedPieces";
import { ThinkingIndicator } from "./ThinkingIndicator";
import { formatClock, formatCost, formatTokens, materialDiff } from "@/lib/chess";
import type { InvalidCue } from "@/lib/useMatchSocket";
import type { Color, PlayerState } from "@/lib/types";

export interface PlayerCardProps {
  player: PlayerState | null;
  opponent: PlayerState | null;
  color: Color;
  /** Interpolated remaining time for display. */
  clockMs: number | null;
  isTurn: boolean;
  thinking: boolean;
  maxInvalid: number;
  invalidCue: InvalidCue | null;
  compact?: boolean;
}

const PROVIDER_NAME: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  local: "Local · llama.cpp",
  engine: "Engine",
  builtin: "Built-in",
};

function providerName(p: string | undefined): string {
  if (!p) return "—";
  return PROVIDER_NAME[p] ?? p;
}

function StatusLine({ player, thinking }: { player: PlayerState | null; thinking: boolean }) {
  if (!player) return <span className="text-xs text-ink-4">Awaiting match</span>;
  if (thinking) return <ThinkingIndicator />;
  const map: Record<string, { text: string; cls: string }> = {
    idle: { text: "Waiting", cls: "text-ink-3" },
    moved: { text: "Moved", cls: "text-ink-3" },
    thinking: { text: "Thinking", cls: "text-amber" },
    invalid: { text: "Invalid response", cls: "text-rose-300" },
    error: { text: "Agent error", cls: "text-rose-300" },
    won: { text: "Winner", cls: "text-emerald" },
    lost: { text: "Defeated", cls: "text-ink-3" },
    drew: { text: "Draw", cls: "text-ink-2" },
  };
  const s = map[player.status] ?? { text: player.status, cls: "text-ink-3" };
  return <span className={`text-xs font-medium tracking-wide ${s.cls}`}>{s.text}</span>;
}

function ColorChip({ color }: { color: Color }) {
  return (
    <span
      aria-label={color}
      className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
        color === "white" ? "bg-board-light" : "bg-[#0b0b0b] ring-1 ring-white/25"
      }`}
    />
  );
}

function Clock({ ms, active, size }: { ms: number | null; active: boolean; size: "lg" | "sm" }) {
  const low = ms !== null && ms < 20_000;
  return (
    <div
      className={`relative overflow-hidden rounded-[10px] font-mono tabular transition-colors duration-300 ${
        size === "lg" ? "px-4 py-2.5 text-[34px] leading-none" : "px-2.5 py-1.5 text-[19px] leading-none"
      } ${active ? "bg-surface-4 text-ink" : "bg-surface-2 text-ink-3"} ${low && active ? "text-[#f08c76]" : ""}`}
    >
      {active && <span className="absolute inset-y-0 left-0 w-[3px] bg-amber" aria-hidden />}
      <span className="font-medium tracking-tight">{formatClock(ms)}</span>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="min-w-0">
      <div className="label-caps !text-[10px]">{label}</div>
      <div className="mt-1 truncate font-mono text-[13px] text-ink-2 tabular">
        {value}
        {sub && <span className="text-ink-4"> {sub}</span>}
      </div>
    </div>
  );
}

export function PlayerCard(props: PlayerCardProps) {
  const { player, opponent, color, clockMs, isTurn, thinking, maxInvalid, invalidCue, compact = false } = props;
  const advantage = player && opponent ? materialDiff(player, opponent) : 0;
  const showInvalid = invalidCue && invalidCue.color === color;
  const label = player?.label ?? (color === "white" ? "White" : "Black");

  if (compact) {
    return (
      <div className={`card flex items-center gap-3 px-3.5 py-2.5 transition-shadow ${isTurn ? "ring-1 ring-amber/25" : ""}`}>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <ColorChip color={color} />
            <span className="truncate font-serif text-[17px] leading-tight text-ink">{label}</span>
            <span className="truncate text-[10.5px] uppercase tracking-[0.12em] text-ink-4">
              {providerName(player?.provider)}
            </span>
          </div>
          <div className="mt-1 flex items-center gap-3">
            <CapturedPieces captured={player?.captured ?? []} advantage={advantage} compact />
            <span className="ml-auto shrink-0">
              <StatusLine player={player} thinking={thinking} />
            </span>
          </div>
        </div>
        <Clock ms={clockMs} active={isTurn} size="sm" />
      </div>
    );
  }

  return (
    <div className={`card relative overflow-hidden p-[18px] transition-shadow duration-500 ${isTurn ? "ring-1 ring-amber/20" : ""}`}>
      <div className="flex items-center gap-2">
        <ColorChip color={color} />
        <span className="label-caps">{providerName(player?.provider)}</span>
        <span className="ml-auto">
          <StatusLine player={player} thinking={thinking} />
        </span>
      </div>

      <h2 className="mt-2.5 font-serif text-[27px] font-[420] leading-[1.05] tracking-[-0.01em] text-ink">{label}</h2>
      <div className="mt-1 truncate font-mono text-[11.5px] text-ink-3" title={player?.model ?? undefined}>
        {player?.model ?? (player ? player.agent_kind : "—")}
      </div>

      <div className="mt-3.5 flex items-end justify-between gap-3">
        <Clock ms={clockMs} active={isTurn} size="lg" />
        <div className="pb-1">
          <CapturedPieces captured={player?.captured ?? []} advantage={advantage} />
        </div>
      </div>

      <div className="mt-4 min-h-[76px]">
        <div className="label-caps !text-[10px]">Commentary</div>
        <AnimatePresence mode="wait" initial={false}>
          {player?.last_commentary ? (
            <motion.blockquote
              key={player.last_commentary}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.35, ease: [0.22, 0.8, 0.24, 1] }}
              className="mt-2"
            >
              <p className="line-clamp-3 font-serif text-[15px] italic leading-snug text-ink-2">
                “{player.last_commentary}”
              </p>
              {player.last_confidence !== null && (
                <div className="mt-2.5 flex items-center gap-2">
                  <div className="h-[3px] w-20 overflow-hidden rounded-full bg-surface-3">
                    <motion.div
                      className="h-full rounded-full bg-emerald"
                      initial={false}
                      animate={{ width: `${Math.round(player.last_confidence * 100)}%` }}
                      transition={{ duration: 0.5 }}
                    />
                  </div>
                  <span className="font-mono text-[11px] text-ink-3 tabular">
                    {Math.round(player.last_confidence * 100)}% confident
                  </span>
                </div>
              )}
            </motion.blockquote>
          ) : (
            <p key="empty" className="mt-2 text-[13px] text-ink-4">
              No commentary yet.
            </p>
          )}
        </AnimatePresence>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-hairline pt-3.5">
        <Stat
          label="Tokens in / out"
          value={player ? `${formatTokens(player.tokens_in)} / ${formatTokens(player.tokens_out)}` : "—"}
        />
        <Stat label="Est. cost" value={player ? formatCost(player.cost_usd) : "—"} />
        <Stat
          label="Avg latency"
          value={player?.avg_latency_ms != null ? `${(player.avg_latency_ms / 1000).toFixed(2)}s` : "—"}
        />
        <Stat
          label="Invalid attempts"
          value={player ? String(player.invalid_attempts) : "—"}
          sub={player ? `/ ${maxInvalid} max` : undefined}
        />
      </div>

      <AnimatePresence>
        {showInvalid && (
          <motion.div
            key={invalidCue.at}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="absolute inset-x-3 bottom-3 rounded-lg bg-[#2a1915] px-3 py-2 text-[12px] text-[#f1b3a5] shadow-card"
          >
            <span className="font-medium">Rejected move · attempt {invalidCue.attempt}/{maxInvalid}</span>
            <span className="block truncate text-[#c99486]">{invalidCue.reason}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
