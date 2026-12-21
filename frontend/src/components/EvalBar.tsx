"use client";

import { motion } from "framer-motion";
import { formatEval, whiteShare } from "@/lib/chess";
import type { EvalRecord } from "@/lib/types";

interface Props {
  evaluation: EvalRecord | null;
  orientation: "white" | "black";
  enabled: boolean;
  direction?: "vertical" | "horizontal";
}

/** Fit the number in a 24px-wide bar: drop the sign and decimals at |eval| >= 10. */
function compactEval(t: string): string {
  const s = t.replace("+", "").replace("−", "");
  const n = Number(s);
  return Number.isFinite(n) && n >= 10 ? String(Math.round(n)) : s;
}

const spring = { type: "spring", stiffness: 90, damping: 20, mass: 0.8 } as const;

/** Stockfish spectator evaluation bar. White fills from White's side of the board. */
export function EvalBar({ evaluation, orientation, enabled, direction = "vertical" }: Props) {
  const share = enabled ? whiteShare(evaluation) : 0.5;
  const text = enabled ? formatEval(evaluation) : "–";
  const whiteAhead = share >= 0.5;
  const flipped = orientation === "black";

  if (direction === "horizontal") {
    // White fills from the left (or right when the board is flipped).
    return (
      <div className="relative h-[6px] w-full overflow-hidden rounded-full bg-[#2a2a2a]" aria-label={`Evaluation ${text}`}>
        <motion.div
          className="absolute inset-y-0 bg-board-light"
          style={flipped ? { right: 0 } : { left: 0 }}
          initial={false}
          animate={{ width: `${share * 100}%` }}
          transition={spring}
        />
        <div className="absolute inset-y-0 left-1/2 w-px bg-black/30" />
      </div>
    );
  }

  return (
    <div
      className="relative h-full w-[24px] shrink-0 overflow-hidden rounded-[6px] bg-[#2a2a2a] shadow-[inset_0_0_0_1px_rgba(0,0,0,0.4)]"
      aria-label={`Evaluation ${text}`}
      title={enabled ? `Stockfish ${text}${evaluation ? ` · depth ${evaluation.depth}` : ""}` : "Evaluation disabled"}
    >
      <motion.div
        className="absolute inset-x-0 bg-board-light"
        style={flipped ? { top: 0 } : { bottom: 0 }}
        initial={false}
        animate={{ height: `${share * 100}%` }}
        transition={spring}
      />
      <div className="absolute inset-x-0 top-1/2 h-px bg-black/25" />
      <span
        className={`absolute inset-x-0 text-center font-mono text-[9.5px] font-semibold tabular leading-none ${
          whiteAhead !== flipped ? "bottom-1.5" : "top-1.5"
        } ${whiteAhead ? "text-[#2a2a2a]" : "text-ink-2"}`}
      >
        {compactEval(text)}
      </span>
    </div>
  );
}
