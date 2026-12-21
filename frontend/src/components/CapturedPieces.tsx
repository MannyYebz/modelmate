import { PIECE_GLYPH, sortCaptured } from "@/lib/chess";

interface Props {
  /** Pieces this player captured (lowercase = black pieces, uppercase = white pieces). */
  captured: string[];
  /** Material advantage over the opponent; shown only when positive. */
  advantage: number;
  compact?: boolean;
}

export function CapturedPieces({ captured, advantage, compact = false }: Props) {
  const sorted = sortCaptured(captured);
  // Group identical pieces so they overlap slightly, like a broadcast graphic.
  const groups: { piece: string; count: number }[] = [];
  for (const p of sorted) {
    const last = groups[groups.length - 1];
    if (last && last.piece === p) last.count += 1;
    else groups.push({ piece: p, count: 1 });
  }
  return (
    <div className={`flex min-h-[20px] items-center gap-1.5 ${compact ? "text-[15px]" : "text-[17px]"}`}>
      {groups.length === 0 && <span className="text-xs text-ink-4">No captures</span>}
      {groups.map(({ piece, count }) => {
        const isWhitePiece = piece === piece.toUpperCase();
        return (
          <span key={piece} className="flex" title={`${count}× ${piece.toLowerCase()}`}>
            {Array.from({ length: count }).map((_, i) => (
              <span
                key={i}
                className={`leading-none ${i > 0 ? "-ml-[0.42em]" : ""} ${
                  isWhitePiece ? "text-ink [text-shadow:0_0_1px_#000]" : "text-ink-3"
                }`}
              >
                {PIECE_GLYPH[piece.toLowerCase()]}
              </span>
            ))}
          </span>
        );
      })}
      {advantage > 0 && <span className="ml-0.5 font-mono text-xs text-ink-3 tabular">+{advantage}</span>}
    </div>
  );
}
