"use client";

import { useEffect, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Header } from "./Header";
import { api, API_URL, downloadPrivate, exportUrl, gamePgnUrl } from "@/lib/api";
import { TERMINATION_TEXT } from "@/lib/chess";

/* Shapes mirror backend/modelmate/analytics/metrics.py; every field is treated as optional. */
interface LeaderRow {
  participant_id?: string;
  label?: string | null;
  model?: string | null;
  kind?: string | null;
  games?: number;
  wins?: number;
  losses?: number;
  draws?: number;
  score?: number;
  win_rate?: number | null;
  avg_cp_loss?: number | null;
  approx_accuracy?: number | null;
  move_quality?: Record<string, number>;
  illegal_rate?: number | null;
  avg_latency_ms?: number | null;
  cost_usd?: number;
  elo?: number | null;
  elo_ci_low?: number | null;
  elo_ci_high?: number | null;
  [k: string]: unknown;
}

interface RecentGame {
  game_id: string;
  white: string;
  black: string;
  result: string;
  termination: string | null;
  plies: number;
  mode?: string;
  ended_at?: number | null;
}

interface Summary {
  total_games?: number;
  finished_games?: number;
  white_wins?: number;
  black_wins?: number;
  draws?: number;
  checkmate_rate?: number | null;
  avg_plies?: number | null;
  terminations?: Record<string, number>;
  total_cost_usd?: number;
  recent?: RecentGame[];
  [k: string]: unknown;
}

const QUALITY_ORDER = ["best", "excellent", "good", "inaccuracy", "mistake", "blunder"] as const;
const QUALITY_COLOR: Record<string, string> = {
  best: "#2F9E77",
  excellent: "#6FB596",
  good: "#8A857A",
  inaccuracy: "#D9A441",
  mistake: "#D9783F",
  blunder: "#C8553D",
};

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(1)}%`);
const num = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "—" : v.toFixed(d));

function rowsOf(data: unknown): LeaderRow[] {
  if (Array.isArray(data)) return data as LeaderRow[];
  if (data && typeof data === "object" && Array.isArray((data as { rows?: unknown }).rows)) {
    return (data as { rows: LeaderRow[] }).rows;
  }
  return [];
}

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="card px-5 py-4">
      <div className="label-caps">{label}</div>
      <div className="mt-2 font-serif text-[32px] leading-none text-ink tabular">{value}</div>
      {sub && <div className="mt-1.5 text-[12px] text-ink-4">{sub}</div>}
    </div>
  );
}

function QualityChart({ rows }: { rows: LeaderRow[] }) {
  const labelCount = new Map<string, number>();
  for (const r of rows) labelCount.set(r.label ?? "", (labelCount.get(r.label ?? "") ?? 0) + 1);
  const nameOf = (r: LeaderRow) => {
    const label = r.label ?? r.participant_id ?? "?";
    return (labelCount.get(r.label ?? "") ?? 0) > 1 && r.model ? `${label} · ${r.model}` : label;
  };
  const data = rows
    .filter((r) => r.move_quality && Object.values(r.move_quality).some((v) => v > 0))
    .map((r) => {
      const mq = r.move_quality ?? {};
      const total = QUALITY_ORDER.reduce((s, q) => s + (mq[q] ?? 0), 0) || 1;
      const out: Record<string, number | string> = { name: nameOf(r) };
      for (const q of QUALITY_ORDER) out[q] = +(((mq[q] ?? 0) / total) * 100).toFixed(1);
      return out;
    });
  if (data.length === 0) {
    return <p className="py-10 text-center text-[13px] text-ink-4">Move-quality data appears once evaluated games are stored.</p>;
  }
  return (
    <>
      <div style={{ height: Math.max(120, data.length * 44 + 20) }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 0, right: 8, bottom: 0, left: 0 }} barCategoryGap={10}>
            <XAxis type="number" domain={[0, 100]} hide />
            <YAxis type="category" dataKey="name" width={130} tickLine={false} axisLine={false} tick={{ fill: "#BDB6A7", fontSize: 12 }} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.03)" }}
              contentStyle={{ background: "#2d2d2d", border: "none", borderRadius: 8, fontSize: 12 }}
              labelStyle={{ color: "#EDE6D6" }}
              itemStyle={{ color: "#BDB6A7" }}
              formatter={(v) => `${String(v)}%`}
            />
            {QUALITY_ORDER.map((q, i) => (
              <Bar
                key={q}
                dataKey={q}
                stackId="q"
                fill={QUALITY_COLOR[q]}
                stroke="#171717"
                strokeWidth={2}
                radius={i === 0 ? [4, 0, 0, 4] : i === QUALITY_ORDER.length - 1 ? [0, 4, 4, 0] : 0}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
        {QUALITY_ORDER.map((q) => (
          <span key={q} className="flex items-center gap-1.5 text-[11.5px] capitalize text-ink-3">
            <span className="h-2 w-2 rounded-sm" style={{ background: QUALITY_COLOR[q] }} />
            {q}
          </span>
        ))}
      </div>
    </>
  );
}

export function Analytics() {
  const [rows, setRows] = useState<LeaderRow[] | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.leaderboard(), api.summary()])
      .then(([lb, s]) => {
        setRows(rowsOf(lb));
        setSummary((s ?? {}) as Summary);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  const s = summary ?? {};
  const terminations = Object.entries(s.terminations ?? {}).sort((a, b) => b[1] - a[1]);
  const termTotal = terminations.reduce((acc, [, n]) => acc + n, 0) || 1;

  return (
    <div className="min-h-svh">
      <Header active="analytics" />
      <main className="mx-auto max-w-[1280px] px-3 pb-16 pt-6 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="label-caps">Research</p>
            <h1 className="mt-1 font-serif text-[40px] leading-none text-ink sm:text-[48px]">Analytics</h1>
            <p className="mt-2 max-w-xl text-[14px] text-ink-3">
              Aggregated from every stored game. Ratings, accuracy and move quality come from the independent spectator engine.
            </p>
          </div>
          <div className="flex gap-2">
            <a href={exportUrl("csv")} onClick={(event) => { event.preventDefault(); void downloadPrivate(exportUrl("csv")); }} className="h-9 rounded-[9px] bg-surface-3 px-3.5 text-[13px] leading-9 text-ink-2 hover:bg-surface-4 hover:text-ink">
              Export CSV
            </a>
            <a href={exportUrl("json")} onClick={(event) => { event.preventDefault(); void downloadPrivate(exportUrl("json")); }} className="h-9 rounded-[9px] bg-surface-3 px-3.5 text-[13px] leading-9 text-ink-2 hover:bg-surface-4 hover:text-ink">
              Export JSON
            </a>
          </div>
        </div>

        {error && (
          <div className="mt-8 rounded-lg bg-[#2a1915] px-4 py-3 text-[13px] text-[#f1b3a5]">
            Could not load analytics from <span className="font-mono">{API_URL}</span>: {error}
          </div>
        )}

        {!error && rows === null && <p className="mt-10 text-[13px] text-ink-3">Loading…</p>}

        {rows !== null && (
          <>
            <div className="mt-8 grid grid-cols-2 gap-3 md:grid-cols-4">
              <Tile label="Games" value={String(s.total_games ?? 0)} sub={`${s.finished_games ?? 0} finished`} />
              <Tile
                label="Results"
                value={`${s.white_wins ?? 0}·${s.draws ?? 0}·${s.black_wins ?? 0}`}
                sub="White wins · draws · Black wins"
              />
              <Tile label="Checkmate rate" value={pct(s.checkmate_rate)} sub={`avg ${num(s.avg_plies, 0)} plies`} />
              <Tile label="Total spend" value={`$${(s.total_cost_usd ?? 0).toFixed(2)}`} sub="Estimated API cost" />
            </div>

            <section className="card mt-6 overflow-hidden">
              <div className="flex items-baseline justify-between px-5 pb-2 pt-5">
                <h2 className="font-serif text-[22px] text-ink">Leaderboard</h2>
                <span className="text-[11.5px] text-ink-4">Elo with 95% interval · approx. accuracy is Lichess-style · finished games only</span>
              </div>
              {rows.length === 0 ? (
                <p className="px-5 pb-8 pt-4 text-[13px] text-ink-4">No games recorded yet. Finish a match to populate the leaderboard.</p>
              ) : (
                <div className="scroll-quiet overflow-x-auto">
                  <table className="w-full min-w-[880px] text-[13px]">
                    <thead>
                      <tr className="text-left">
                        {["#", "Participant", "Elo", "G", "W", "D", "L", "Score", "Win %", "Approx. accuracy", "Avg CPL", "Illegal", "Latency", "Cost"].map((h) => (
                          <th key={h} className="label-caps whitespace-nowrap px-3 py-2.5 !text-[10px] first:pl-5 last:pr-5">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={r.participant_id ?? i} className="border-t border-hairline">
                          <td className="px-3 py-3 pl-5 font-mono text-ink-4 tabular">{i + 1}</td>
                          <td className="px-3 py-3">
                            <div className="font-serif text-[15.5px] text-ink">{r.label ?? r.participant_id}</div>
                            <div className="font-mono text-[11px] text-ink-4">{r.model ?? r.kind}</div>
                          </td>
                          <td className="whitespace-nowrap px-3 py-3 font-mono tabular text-ink">
                            {num(r.elo)}
                            {r.elo_ci_low != null && r.elo_ci_high != null && (
                              <span className="ml-1 text-[11px] text-ink-4">
                                [{num(r.elo_ci_low)}–{num(r.elo_ci_high)}]
                              </span>
                            )}
                          </td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{r.games ?? 0}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{r.wins ?? 0}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{r.draws ?? 0}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{r.losses ?? 0}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink">{num(r.score, 1)}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{pct(r.win_rate)}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{r.approx_accuracy != null ? `${num(r.approx_accuracy, 1)}%` : "—"}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{num(r.avg_cp_loss, 1)}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">{pct(r.illegal_rate)}</td>
                          <td className="px-3 py-3 font-mono tabular text-ink-2">
                            {r.avg_latency_ms != null ? `${(r.avg_latency_ms / 1000).toFixed(2)}s` : "—"}
                          </td>
                          <td className="px-3 py-3 pr-5 font-mono tabular text-ink-2">${(r.cost_usd ?? 0).toFixed(3)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[1.4fr_1fr]">
              <section className="card p-5">
                <h2 className="font-serif text-[22px] text-ink">Move quality</h2>
                <p className="mb-4 mt-1 text-[12px] text-ink-4">Share of each participant’s moves by centipawn-loss class.</p>
                <QualityChart rows={rows} />
              </section>
              <section className="card p-5">
                <h2 className="font-serif text-[22px] text-ink">How games end</h2>
                <div className="mt-4 space-y-2.5">
                  {terminations.length === 0 && <p className="text-[13px] text-ink-4">No games yet.</p>}
                  {terminations.map(([t, n]) => (
                    <div key={t}>
                      <div className="flex justify-between text-[12.5px]">
                        <span className="capitalize text-ink-2">{(TERMINATION_TEXT[t] ?? t).replace(/^(by|on|after|—)\s*/, "").replace(/_/g, " ")}</span>
                        <span className="font-mono text-ink-3 tabular">{n}</span>
                      </div>
                      <div className="mt-1 h-[4px] overflow-hidden rounded-full bg-surface-3">
                        <div className="h-full rounded-full bg-ink-3" style={{ width: `${(n / termTotal) * 100}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>

            {s.recent && s.recent.length > 0 && (
              <section className="card mt-6 overflow-hidden">
                <h2 className="px-5 pb-2 pt-5 font-serif text-[22px] text-ink">Recent games</h2>
                <div className="scroll-quiet overflow-x-auto">
                  <table className="w-full min-w-[640px] text-[13px]">
                    <tbody>
                      {s.recent.map((g) => (
                        <tr key={g.game_id} className="border-t border-hairline">
                          <td className="px-5 py-2.5 text-ink-2">{g.white}</td>
                          <td className="px-3 py-2.5 text-center font-mono text-ink tabular">{g.result}</td>
                          <td className="px-3 py-2.5 text-ink-2">{g.black}</td>
                          <td className="px-3 py-2.5 text-ink-3">{g.termination?.replace(/_/g, " ") ?? "—"}</td>
                          <td className="px-3 py-2.5 font-mono text-ink-4 tabular">{g.plies} ply</td>
                          <td className="px-3 py-2.5 text-ink-4">{g.mode ?? ""}</td>
                          <td className="px-5 py-2.5 text-right">
                            <a href={gamePgnUrl(g.game_id)} onClick={(event) => { event.preventDefault(); void downloadPrivate(gamePgnUrl(g.game_id)); }} className="text-[12px] text-amber hover:underline">
                              PGN
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
