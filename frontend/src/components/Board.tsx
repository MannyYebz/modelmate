"use client";

import { useMemo, type ReactNode } from "react";
import { Chessboard } from "react-chessboard";
import type { CSSProperties } from "react";

interface Props {
  fen: string;
  orientation: "white" | "black";
  lastMoveUci: string | null;
  checkSquare: string | null;
  /** Disable animation while scrubbing through history so jumps are instant. */
  animate: boolean;
  children?: ReactNode;
}

// Solid tints per square colour so the amber highlight never turns muddy on sage.
const LAST_MOVE_LIGHT: CSSProperties = { backgroundColor: "#F1DBA2" };
const LAST_MOVE_DARK: CSSProperties = { backgroundColor: "#C4A65B" };
const isLight = (sq: string) => (sq.charCodeAt(0) - 97 + Number(sq[1])) % 2 === 0;
const CHECK: CSSProperties = {
  backgroundImage:
    "radial-gradient(circle at center, rgba(214,64,48,0.95) 0%, rgba(214,64,48,0.55) 38%, rgba(214,64,48,0) 72%)",
};

const notation: CSSProperties = {
  fontFamily: "var(--font-sans)",
  fontSize: "clamp(8px, 1.1vw, 11px)",
  fontWeight: 600,
};

/** Presentational, non-interactive board. Position always comes from the server. */
export function Board({ fen, orientation, lastMoveUci, checkSquare, animate, children }: Props) {
  const squareStyles = useMemo(() => {
    const s: Record<string, CSSProperties> = {};
    if (lastMoveUci && lastMoveUci.length >= 4) {
      for (const sq of [lastMoveUci.slice(0, 2), lastMoveUci.slice(2, 4)]) {
        s[sq] = isLight(sq) ? LAST_MOVE_LIGHT : LAST_MOVE_DARK;
      }
    }
    if (checkSquare) s[checkSquare] = { ...(s[checkSquare] ?? {}), ...CHECK };
    return s;
  }, [lastMoveUci, checkSquare]);

  return (
    <div className="mm-board relative aspect-square w-full overflow-hidden rounded-[10px] shadow-board">
      <Chessboard
        options={{
          id: "arena",
          position: fen,
          boardOrientation: orientation,
          allowDragging: false,
          allowDrawingArrows: false,
          showAnimations: animate,
          animationDurationInMs: 360,
          squareStyles,
          boardStyle: { borderRadius: 0 },
          lightSquareStyle: { backgroundColor: "#EDE6D6" },
          darkSquareStyle: { backgroundColor: "#7A9461" },
          lightSquareNotationStyle: { ...notation, color: "#7A9461" },
          darkSquareNotationStyle: { ...notation, color: "#EDE6D6" },
        }}
      />
      {children}
    </div>
  );
}
