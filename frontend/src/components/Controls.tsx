"use client";

import type { ReactNode } from "react";
import type { MatchStatus } from "@/lib/types";
import { downloadPrivate } from "@/lib/api";

const Icon = {
  first: <path d="M6 5v14M18 6l-8 6 8 6V6z" />,
  prev: <path d="M15 6l-6 6 6 6" />,
  next: <path d="M9 6l6 6-6 6" />,
  last: <path d="M18 5v14M6 6l8 6-8 6V6z" />,
  flip: <path d="M7 4v13m0 0l-3-3m3 3l3-3M17 20V7m0 0l-3 3m3-3l3 3" />,
  download: <path d="M12 4v11m0 0l-4-4m4 4l4-4M5 20h14" />,
  pause: <path d="M8 5v14M16 5v14" />,
  play: <path d="M7 5l12 7-12 7V5z" />,
  stop: <rect x="6" y="6" width="12" height="12" rx="1.5" />,
  reset: <path d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4" />,
  plus: <path d="M12 5v14M5 12h14" />,
};

function Svg({ children }: { children: ReactNode }) {
  return (
    <svg viewBox="0 0 24 24" className="h-[15px] w-[15px]" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {children}
    </svg>
  );
}

interface BtnProps {
  onClick?: () => void;
  disabled?: boolean;
  children: ReactNode;
  title: string;
  variant?: "primary" | "ghost" | "quiet";
  className?: string;
}

export function Btn({ onClick, disabled, children, title, variant = "ghost", className = "" }: BtnProps) {
  const base =
    "inline-flex h-9 items-center justify-center gap-1.5 whitespace-nowrap rounded-[9px] px-3 text-[13px] font-medium transition-[background-color,color,opacity,transform] duration-150 active:scale-[0.97] disabled:pointer-events-none disabled:opacity-35";
  const styles = {
    primary: "bg-ink text-[#151515] hover:bg-white",
    ghost: "bg-surface-3 text-ink-2 hover:bg-surface-4 hover:text-ink",
    quiet: "text-ink-3 hover:bg-surface-3 hover:text-ink",
  }[variant];
  return (
    <button type="button" onClick={onClick} disabled={disabled} title={title} aria-label={title} className={`${base} ${styles} ${className}`}>
      {children}
    </button>
  );
}

interface MatchControlsProps {
  status: MatchStatus | null;
  busy: boolean;
  onNew: () => void;
  onPause: () => void;
  onResume: () => void;
  onStop: () => void;
  onReset: () => void;
}

export function MatchControls({ status, busy, onNew, onPause, onResume, onStop, onReset }: MatchControlsProps) {
  const running = status === "running";
  const paused = status === "paused";
  const live = running || paused || status === "pending";
  return (
    <div className="flex flex-wrap items-center gap-1.5 lg:flex-nowrap">
      <Btn variant="primary" onClick={onNew} title="New match" disabled={busy}>
        <Svg>{Icon.plus}</Svg>
        New match
      </Btn>
      {paused ? (
        <Btn onClick={onResume} title="Resume" disabled={busy}>
          <Svg>{Icon.play}</Svg>
          Resume
        </Btn>
      ) : (
        <Btn onClick={onPause} title="Pause" disabled={busy || !running}>
          <Svg>{Icon.pause}</Svg>
          Pause
        </Btn>
      )}
      <Btn onClick={onStop} title="Stop" disabled={busy || !live}>
        <Svg>{Icon.stop}</Svg>
        Stop
      </Btn>
      <Btn onClick={onReset} title="Reset (stop and clear the board)" variant="quiet" disabled={busy || status === null} className="!px-2.5">
        <Svg>{Icon.reset}</Svg>
              </Btn>
    </div>
  );
}

interface NavProps {
  ply: number;
  maxPly: number;
  live: boolean;
  onGo: (ply: number) => void;
  onLive: () => void;
  onFlip: () => void;
  pgnUrl: string | null;
}

export function MoveNav({ ply, maxPly, live, onGo, onLive, onFlip, pgnUrl }: NavProps) {
  return (
    <div className="flex items-center gap-0.5">
      <Btn variant="quiet" title="First move" onClick={() => onGo(0)} disabled={ply === 0} className="!w-8 !px-0">
        <Svg>{Icon.first}</Svg>
      </Btn>
      <Btn variant="quiet" title="Previous move" onClick={() => onGo(Math.max(0, ply - 1))} disabled={ply === 0} className="!w-8 !px-0">
        <Svg>{Icon.prev}</Svg>
      </Btn>
      <Btn variant="quiet" title="Next move" onClick={() => onGo(Math.min(maxPly, ply + 1))} disabled={ply >= maxPly} className="!w-8 !px-0">
        <Svg>{Icon.next}</Svg>
      </Btn>
      <Btn variant="quiet" title="Last move" onClick={() => onGo(maxPly)} disabled={ply >= maxPly} className="!w-8 !px-0">
        <Svg>{Icon.last}</Svg>
      </Btn>
      <button
        type="button"
        onClick={onLive}
        className={`ml-1 inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[11px] font-semibold uppercase tracking-[0.12em] transition-colors ${
          live ? "bg-emerald-soft text-emerald" : "bg-surface-3 text-ink-3 hover:text-ink"
        }`}
        title="Follow the live game"
      >
        <span className={`h-1.5 w-1.5 rounded-full ${live ? "bg-emerald" : "bg-ink-4"}`} />
        Live
      </button>
      <span className="mx-0.5 h-5 w-px bg-hairline" />
      <Btn variant="quiet" title="Flip board" onClick={onFlip} className="!w-8 !px-0">
        <Svg>{Icon.flip}</Svg>
      </Btn>
      {pgnUrl ? (
        <a
          href={pgnUrl}
          onClick={(event) => { event.preventDefault(); void downloadPrivate(pgnUrl); }}
          download
          className="inline-flex h-9 items-center gap-1.5 rounded-[9px] px-2 text-[13px] font-medium text-ink-3 transition-colors hover:bg-surface-3 hover:text-ink"
          title="Download PGN"
        >
          <Svg>{Icon.download}</Svg>
          PGN
        </a>
      ) : (
        <span className="inline-flex h-9 items-center gap-1.5 px-2.5 text-[13px] text-ink-4 opacity-50">
          <Svg>{Icon.download}</Svg>
          PGN
        </span>
      )}
    </div>
  );
}
