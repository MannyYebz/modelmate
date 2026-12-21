"use client";

import {
  Area,
  AreaChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";
import type { NameType, ValueType } from "recharts/types/component/DefaultTooltipContent";
import { evalCpForGraph, formatEval, QUALITY_META } from "@/lib/chess";
import type { EvalRecord, MoveRecord } from "@/lib/types";

interface Props {
  evals: EvalRecord[];
  moves: MoveRecord[];
  activePly: number;
  enabled: boolean;
  onSelect: (ply: number) => void;
  height?: number;
}

interface Point {
  ply: number;
  cp: number;
  pos: number;
  neg: number;
  label: string;
  san: string;
  quality: EvalRecord["quality"];
}

function moveLabel(ply: number, moves: MoveRecord[]): string {
  if (ply === 0) return "Start";
  const m = moves[ply - 1];
  if (!m) return `Ply ${ply}`;
  const n = Math.ceil(ply / 2);
  return `${n}${m.color === "white" ? "." : "…"} ${m.san}`;
}

function GraphTooltip({ active, payload }: TooltipContentProps<ValueType, NameType>) {
  if (!active || !payload?.length) return null;
  const p = payload[0]?.payload as Point | undefined;
  if (!p) return null;
  const meta = p.quality ? QUALITY_META[p.quality] : null;
  return (
    <div className="rounded-lg bg-surface-4 px-3 py-2 text-[12px] shadow-card">
      <div className="font-mono text-ink">{p.label}</div>
      <div className="mt-0.5 flex items-center gap-2 font-mono text-ink-2 tabular">
        {p.san}
        {meta && meta.glyph && <span className={meta.className}>{meta.label}</span>}
      </div>
    </div>
  );
}

/** Spectator evaluation over the game (centipawns, White POV, clamped ±1000). */
export function EvalGraph({ evals, moves, activePly, enabled, onSelect, height = 150 }: Props) {
  if (!enabled) {
    return <p className="py-8 text-center text-[13px] text-ink-4">Engine evaluation is disabled for this match.</p>;
  }
  const data: Point[] = [...evals]
    .sort((a, b) => a.ply - b.ply)
    .flatMap((e) => {
      const cp = evalCpForGraph(e);
      if (cp === null) return [];
      return [
        {
          ply: e.ply,
          cp,
          pos: Math.max(0, cp),
          neg: Math.min(0, cp),
          label: moveLabel(e.ply, moves),
          san: formatEval(e),
          quality: e.quality,
        },
      ];
    });

  if (data.length < 2) {
    return <p className="py-8 text-center text-[13px] text-ink-4">The evaluation curve builds as moves are played.</p>;
  }
  const peak = Math.max(150, ...data.map((d) => Math.abs(d.cp)));
  const bound = Math.min(1000, Math.ceil(peak / 100) * 100);

  return (
    <div style={{ height }} className="w-full select-none">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 6, right: 4, bottom: 0, left: 4 }}
          onClick={(state) => {
            const idx = state?.activeTooltipIndex;
            if (idx === undefined || idx === null) return;
            const point = data[Number(idx)];
            if (point) onSelect(point.ply);
          }}
          style={{ cursor: "pointer" }}
        >
          <XAxis dataKey="ply" type="number" domain={["dataMin", "dataMax"]} hide />
          <YAxis domain={[-bound, bound]} hide allowDataOverflow />
          <ReferenceLine y={0} stroke="rgba(255,255,255,0.12)" strokeWidth={1} />
          <Area
            type="monotone"
            dataKey="pos"
            baseValue={0}
            stroke="#EDE6D6"
            strokeOpacity={0.9}
            strokeWidth={1.5}
            fill="#EDE6D6"
            fillOpacity={0.22}
            isAnimationActive={false}
            activeDot={false}
          />
          <Area
            type="monotone"
            dataKey="neg"
            baseValue={0}
            stroke="#8a857a"
            strokeWidth={1.5}
            fill="#000000"
            fillOpacity={0.45}
            isAnimationActive={false}
            activeDot={false}
          />
          <ReferenceLine x={activePly} stroke="#D9A441" strokeOpacity={0.7} strokeWidth={1.5} />
          <Tooltip
            content={GraphTooltip}
            cursor={{ stroke: "rgba(237,230,214,0.25)", strokeWidth: 1 }}
            isAnimationActive={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
