"use client";

import { useEffect, useRef } from "react";
import { QUALITY_META } from "@/lib/chess";
import type { EvalRecord, MoveRecord } from "@/lib/types";

interface Props {
  moves: MoveRecord[];
  evals: EvalRecord[];
  /** Ply currently shown on the board. */
  activePly: number;
  /** True when following the live game (auto-scroll to the end). */
  live: boolean;
  onSelect: (ply: number) => void;
  /** Starting move number / side when the game starts from a custom FEN. */
  startsWithBlack?: boolean;
  maxHeightClass?: string;
}

export function MoveList({ moves, evals, activePly, live, onSelect, startsWithBlack = false, maxHeightClass = "max-h-[300px]" }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const qualityByPly = new Map<number, EvalRecord["quality"]>();
  for (const e of evals) if (e.ply > 0) qualityByPly.set(e.ply, e.quality);

  // Build rows of [white, black] with optional leading gap for black-to-move starts.
  const cells: (MoveRecord | null)[] = startsWithBlack ? [null, ...moves] : [...moves];
  const rows: { n: number; white: MoveRecord | null; black: MoveRecord | null }[] = [];
  for (let i = 0; i < cells.length; i += 2) {
    rows.push({ n: i / 2 + 1, white: cells[i] ?? null, black: cells[i + 1] ?? null });
  }

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (live) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
      return;
    }
    const active = el.querySelector<HTMLElement>(`[data-ply="${activePly}"]`);
    if (active) {
      const top = active.offsetTop - el.clientHeight / 2;
      el.scrollTo({ top, behavior: "smooth" });
    }
  }, [moves.length, live, activePly]);

  const renderCell = (m: MoveRecord | null) => {
    if (!m) return <span className="px-2 py-1 text-ink-4">…</span>;
    const q = qualityByPly.get(m.ply) ?? null;
    const meta = q ? QUALITY_META[q] : null;
    const active = m.ply === activePly;
    return (
      <button
        key={m.ply}
        data-ply={m.ply}
        type="button"
        onClick={() => onSelect(m.ply)}
        title={meta ? meta.label : undefined}
        className={`group flex w-full items-center gap-1 rounded-md px-2 py-1 text-left font-mono text-[13px] transition-colors ${
          active ? "bg-surface-4 text-ink" : "text-ink-2 hover:bg-surface-3"
        }`}
      >
        <span>{m.san}</span>
        {meta && meta.glyph && <span className={`text-[11px] font-semibold ${meta.className}`}>{meta.glyph}</span>}
        {m.attempts > 1 && (
          <span className="ml-auto text-[10px] text-rose-300/70" title={`${m.attempts - 1} invalid attempt(s) before this move`}>
            ×{m.attempts - 1}
          </span>
        )}
      </button>
    );
  };

  return (
    <div ref={scrollRef} className={`scroll-quiet relative overflow-y-auto ${maxHeightClass}`}>
      {rows.length === 0 ? (
        <p className="px-1 py-6 text-center text-[13px] text-ink-4">Moves will appear here.</p>
      ) : (
        <table className="w-full table-fixed border-separate border-spacing-y-[2px]">
          <tbody>
            {rows.map((r) => (
              <tr key={r.n}>
                <td className="w-9 pr-1 text-right font-mono text-[11.5px] text-ink-4 tabular">{r.n}.</td>
                <td className="w-[45%]">{renderCell(r.white)}</td>
                <td className="w-[45%]">{r.black ? renderCell(r.black) : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
