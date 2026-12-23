"use client";

import { Chess } from "chess.js";
import { useEffect, useMemo, useState } from "react";
import { Board } from "./Board";
import showcase from "@/lib/showcase.json";

export function Showcase() {
  const positions = useMemo(() => {
    const board = new Chess();
    const result = [{ fen: board.fen(), san: "Starting position" }];
    for (const uci of showcase.moves) {
      const move = board.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
      result.push({ fen: board.fen(), san: move.san });
    }
    return result;
  }, []);
  const [ply, setPly] = useState(0);
  const [playing, setPlaying] = useState(false);
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setPly((current) => Math.min(current + 1, positions.length - 1)), 800);
    return () => clearInterval(timer);
  }, [playing, positions.length]);
  const atEnd = ply === positions.length - 1;
  return (
    <section className="card mx-auto my-5 grid max-w-[900px] gap-6 p-5 md:grid-cols-2" aria-label="Saved showcase replay">
      <div className="flex flex-col justify-center gap-4">
        <p className="label-caps">Instant showcase · no API key</p>
        <h2 className="font-serif text-3xl">{showcase.white} vs {showcase.black}</h2>
        <p className="text-sm leading-relaxed text-ink-3">
          A real, reproducible match from ModelMate’s free bots. Seed {showcase.seed};
          {" "}{showcase.moves.length} plies; {showcase.result} by {showcase.termination}.
          This is a saved replay, not a live LLM match. It works while the server sleeps.
        </p>
        <div className="flex gap-3">
          <button type="button" className="rounded-lg bg-ink px-4 py-2 text-sm text-canvas"
            onClick={() => { if (atEnd) setPly(0); setPlaying(atEnd || !playing); }}>
            {playing && !atEnd ? "Pause replay" : "Play replay"}
          </button>
          <button type="button" className="text-sm text-ink-3" onClick={() => { setPly(0); setPlaying(false); }}>
            Reset
          </button>
        </div>
        <label className="text-sm text-ink-3">
          Move {ply} / {showcase.moves.length}: {positions[ply].san}
          <input type="range" min={0} max={positions.length - 1} value={ply} className="mt-2 w-full"
            onChange={(event) => { setPly(Number(event.target.value)); setPlaying(false); }} />
        </label>
      </div>
      <Board fen={positions[ply].fen} orientation="white" lastMoveUci={showcase.moves[ply - 1] ?? null}
        checkSquare={null} animate />
    </section>
  );
}
