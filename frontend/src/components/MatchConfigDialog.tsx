"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState, type ReactNode } from "react";
import { api, API_URL, type Credentials } from "@/lib/api";
import type { AgentInfo, AgentSpec, Color, MatchConfig, MatchState } from "@/lib/types";

interface Props {
  open: boolean;
  onClose: () => void;
  onCreated: (state: MatchState) => void;
}

const FALLBACK: MatchConfig = {
  white: { kind: "random" },
  black: { kind: "heuristic" },
  num_games: 1,
  alternate_colors: true,
  time_control: { initial_seconds: 300, increment_seconds: 2, per_move_timeout_seconds: 60 },
  move_delay_ms: 600,
  start_fen: null,
  eval_enabled: true,
  eval_depth: 12,
  mode: "assisted",
  max_invalid_attempts: 3,
  max_cost_usd: 1,
  seed: null,
};

function Section({ title, children, hint }: { title: string; children: ReactNode; hint?: string }) {
  return (
    <section className="border-t border-hairline px-6 py-5 first:border-t-0">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h3 className="label-caps">{title}</h3>
        {hint && <span className="text-[11px] text-ink-4">{hint}</span>}
      </div>
      {children}
    </section>
  );
}

function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block min-w-0">
      <span className="mb-1.5 block text-[12px] text-ink-3">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-ink-4">{hint}</span>}
    </label>
  );
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex items-center gap-2.5 text-[13px] text-ink-2"
    >
      <span className={`relative h-[18px] w-[32px] shrink-0 rounded-full transition-colors ${checked ? "bg-emerald" : "bg-surface-4"}`}>
        <span
          className={`absolute top-[2px] h-[14px] w-[14px] rounded-full bg-ink shadow transition-transform duration-200 ${
            checked ? "translate-x-[16px]" : "translate-x-[2px]"
          }`}
        />
      </span>
      {label}
    </button>
  );
}

function numOrNull(v: string): number | null {
  if (v.trim() === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function PlayerPicker({
  color,
  spec,
  agents,
  onChange,
}: {
  color: Color;
  spec: AgentSpec;
  agents: AgentInfo[];
  onChange: (s: AgentSpec) => void;
}) {
  const info = agents.find((a) => a.kind === spec.kind);
  const isLLM = spec.kind === "openai" || spec.kind === "anthropic" || spec.kind === "llamacpp";
  return (
    <div className="min-w-0">
      <div className="mb-2 flex items-center gap-2">
        <span className={`h-2.5 w-2.5 rounded-full ${color === "white" ? "bg-board-light" : "bg-black ring-1 ring-white/25"}`} />
        <span className="font-serif text-[18px] capitalize text-ink">{color}</span>
      </div>
      <div className="space-y-1">
        {agents.map((a) => {
          const selected = a.kind === spec.kind;
          return (
            <button
              key={a.kind}
              type="button"
              disabled={!a.available}
              onClick={() => onChange({ kind: a.kind })}
              title={a.unavailable_reason ?? undefined}
              className={`flex w-full items-start gap-2.5 rounded-[9px] px-3 py-2 text-left transition-colors ${
                selected ? "bg-surface-4 ring-1 ring-amber/40" : "bg-surface-2 hover:bg-surface-3"
              } disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:bg-surface-2`}
            >
              <span
                className={`mt-[5px] h-2 w-2 shrink-0 rounded-full ${selected ? "bg-amber" : "bg-surface-4"}`}
                aria-hidden
              />
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                  <span className="text-[13.5px] font-medium text-ink">{a.label}</span>
                  {a.paid && <span className="rounded bg-amber-soft px-1.5 py-px text-[9.5px] font-semibold uppercase tracking-wider text-amber">Paid</span>}
                </span>
                <span className="block truncate font-mono text-[11px] text-ink-4">
                  {a.available ? (a.default_model ?? a.provider) : (a.unavailable_reason ?? "Unavailable")}
                </span>
              </span>
            </button>
          );
        })}
      </div>
      {(isLLM || spec.kind === "stockfish") && (
        <div className="mt-3 space-y-3">
          {isLLM && (
            <Field label="Model override">
              <input
                className="field font-mono !text-[12.5px]"
                placeholder={info?.default_model ?? "server default"}
                value={spec.model ?? ""}
                onChange={(e) => onChange({ ...spec, model: e.target.value || null })}
              />
            </Field>
          )}
          <div className="grid grid-cols-2 gap-2">
            {info && info.reasoning_options.length > 0 && (
              <Field label="Reasoning effort">
                <select
                  className="field"
                  value={spec.reasoning_effort ?? ""}
                  onChange={(e) => onChange({ ...spec, reasoning_effort: e.target.value || null })}
                >
                  <option value="">Default</option>
                  {info.reasoning_options.map((o) => (
                    <option key={o} value={o}>
                      {o}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            {isLLM && (
              <Field label="Max output tokens">
                <input
                  className="field tabular"
                  inputMode="numeric"
                  placeholder="default"
                  value={spec.max_output_tokens ?? ""}
                  onChange={(e) => onChange({ ...spec, max_output_tokens: numOrNull(e.target.value) })}
                />
              </Field>
            )}
            {spec.kind === "stockfish" && (
              <Field label="Skill level (0–20)">
                <input
                  className="field tabular"
                  inputMode="numeric"
                  placeholder="20"
                  value={String((spec.options?.skill_level as number | undefined) ?? "")}
                  onChange={(e) => {
                    const n = numOrNull(e.target.value);
                    const opts = { ...(spec.options ?? {}) };
                    if (n === null) delete opts.skill_level;
                    else opts.skill_level = n;
                    onChange({ ...spec, options: opts });
                  }}
                />
              </Field>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function MatchConfigDialog({ open, onClose, onCreated }: Props) {
  const [agents, setAgents] = useState<AgentInfo[] | null>(null);
  const [config, setConfig] = useState<MatchConfig>(FALLBACK);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [credentials, setCredentials] = useState<Credentials>({});
  const [consent, setConsent] = useState(false);
  const paidProviders = (["openai", "anthropic"] as const).filter(
    (provider) => config.white.kind === provider || config.black.kind === provider,
  );
  const close = () => {
    setCredentials({});
    setConsent(false);
    onClose();
  };

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    Promise.all([api.agents(), api.defaults()])
      .then(([a, d]) => {
        if (cancelled) return;
        setAgents(a);
        setConfig(d);
        setLoadError(null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setLoadError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setCredentials({});
        setConsent(false);
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const set = <K extends keyof MatchConfig>(k: K, v: MatchConfig[K]) => setConfig((c) => ({ ...c, [k]: v }));
  const tc = config.time_control;
  const setTc = (patch: Partial<MatchConfig["time_control"]>) => set("time_control", { ...tc, ...patch });

  const whiteOk = agents?.find((a) => a.kind === config.white.kind)?.available ?? false;
  const blackOk = agents?.find((a) => a.kind === config.black.kind)?.available ?? false;
  const canSubmit = !!agents && whiteOk && blackOk && !submitting && (paidProviders.length === 0 || (
    consent && paidProviders.every((provider) => credentials[provider]?.api_key.trim()
      && (credentials[provider]?.input_price_per_mtok ?? 0) > 0
      && (credentials[provider]?.output_price_per_mtok ?? 0) > 0)
  ));

  const submit = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const selected: Credentials = {};
      for (const provider of paidProviders) selected[provider] = credentials[provider];
      const state = await api.createMatch(config, selected);
      onCreated(state);
      close();
    } catch (e) {
      setSubmitError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex justify-end" initial={{ opacity: 1 }} exit={{ opacity: 1 }}>
          <motion.div
            className="absolute inset-0 bg-black/60 backdrop-blur-[2px]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={close}
          />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label="New match"
            className="relative flex h-full w-full max-w-[560px] flex-col bg-surface-1 shadow-[-30px_0_60px_-20px_rgba(0,0,0,0.7)]"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 260, damping: 32 }}
          >
            <header className="flex items-start justify-between px-6 pb-4 pt-6">
              <div>
                <p className="label-caps">Configure</p>
                <h2 className="mt-1 font-serif text-[30px] leading-none text-ink">New match</h2>
              </div>
              <button type="button" onClick={close} className="rounded-md p-1.5 text-ink-3 hover:bg-surface-3 hover:text-ink" aria-label="Close">
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round">
                  <path d="M6 6l12 12M18 6L6 18" />
                </svg>
              </button>
            </header>

            <div className="scroll-quiet flex-1 overflow-y-auto pb-4">
              {loadError && (
                <div className="mx-6 mb-4 rounded-lg bg-[#2a1915] px-4 py-3 text-[13px] text-[#f1b3a5]">
                  Could not reach the backend at <span className="font-mono">{API_URL}</span>: {loadError}
                </div>
              )}
              {!agents && !loadError && <p className="px-6 py-10 text-[13px] text-ink-3">Loading agents…</p>}
              {agents && (
                <>
                  <Section title="Private by default">
                    <p className="text-[13px] leading-relaxed text-ink-3">
                      Only this browser can access your match until you choose Make public. Clearing browser storage
                      loses access. Demo matches and history may disappear when the free server restarts.
                    </p>
                  </Section>
                  <Section title="Competitors" hint="Unavailable agents need credentials or authorization">
                    <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
                      <PlayerPicker color="white" spec={config.white} agents={agents} onChange={(s) => set("white", s)} />
                      <PlayerPicker color="black" spec={config.black} agents={agents} onChange={(s) => set("black", s)} />
                    </div>
                    <button
                      type="button"
                      onClick={() => setConfig((c) => ({ ...c, white: c.black, black: c.white }))}
                      className="mt-3 text-[12px] text-ink-3 underline-offset-4 hover:text-ink hover:underline"
                    >
                      Swap colours
                    </button>
                  </Section>

                  {paidProviders.length > 0 && (
                    <Section title="Your API credentials" hint="Never saved to match history">
                      <p className="mb-4 text-[12px] leading-relaxed text-ink-3">
                        Keys are sent over HTTPS to this server and held in memory while your match runs.
                        They are not stored in browser storage, the database, or application logs.
                        Use a dedicated, limited API key. Chat subscriptions and API billing are separate.
                      </p>
                      {paidProviders.map((provider) => {
                        const value = credentials[provider] ?? { api_key: "", input_price_per_mtok: 0, output_price_per_mtok: 0 };
                        const update = (patch: Partial<typeof value>) => setCredentials((current) => ({
                          ...current, [provider]: { ...value, ...patch },
                        }));
                        return (
                          <div key={provider} className="mb-4 space-y-3">
                            <Field label={`${provider === "openai" ? "OpenAI" : "Anthropic"} API key`}>
                              <input type="password" autoComplete="off" spellCheck={false} className="field"
                                value={value.api_key} onChange={(event) => update({ api_key: event.target.value })} />
                            </Field>
                            <div className="grid grid-cols-2 gap-3">
                              <Field label="Input USD / million tokens">
                                <input type="number" min="0.000001" step="any" className="field"
                                  value={value.input_price_per_mtok || ""}
                                  onChange={(event) => update({ input_price_per_mtok: Number(event.target.value) })} />
                              </Field>
                              <Field label="Output USD / million tokens">
                                <input type="number" min="0.000001" step="any" className="field"
                                  value={value.output_price_per_mtok || ""}
                                  onChange={(event) => update({ output_price_per_mtok: Number(event.target.value) })} />
                              </Field>
                            </div>
                          </div>
                        );
                      })}
                      <label className="flex items-start gap-2 text-[12px] leading-relaxed text-ink-3">
                        <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
                        I authorize API charges to my account. I checked my model and token prices with my provider.
                        The spend cap is an estimate, checked between requests; a request may exceed it.
                      </label>
                    </Section>
                  )}

                  <Section title="Time control">
                    <div className="grid grid-cols-3 gap-2.5">
                      <Field label="Initial (min)" hint="Blank = untimed">
                        <input
                          className="field tabular"
                          inputMode="decimal"
                          value={tc.initial_seconds === null ? "" : String(tc.initial_seconds / 60)}
                          onChange={(e) => {
                            const n = numOrNull(e.target.value);
                            setTc({ initial_seconds: n === null ? null : Math.round(n * 60) });
                          }}
                        />
                      </Field>
                      <Field label="Increment (s)">
                        <input
                          className="field tabular"
                          inputMode="decimal"
                          value={String(tc.increment_seconds)}
                          onChange={(e) => setTc({ increment_seconds: numOrNull(e.target.value) ?? 0 })}
                        />
                      </Field>
                      <Field label="Per-move cap (s)">
                        <input
                          className="field tabular"
                          inputMode="decimal"
                          value={String(tc.per_move_timeout_seconds)}
                          onChange={(e) => setTc({ per_move_timeout_seconds: numOrNull(e.target.value) ?? 60 })}
                        />
                      </Field>
                    </div>
                    <div className="mt-3 grid grid-cols-3 gap-2.5">
                      <Field label="Move delay (ms)">
                        <input
                          className="field tabular"
                          inputMode="numeric"
                          value={String(config.move_delay_ms)}
                          onChange={(e) => set("move_delay_ms", numOrNull(e.target.value) ?? 0)}
                        />
                      </Field>
                      <Field label="Games">
                        <input
                          className="field tabular"
                          inputMode="numeric"
                          value={String(config.num_games)}
                          onChange={(e) => set("num_games", Math.max(1, numOrNull(e.target.value) ?? 1))}
                        />
                      </Field>
                      <div className="flex items-end pb-2">
                        <Toggle checked={config.alternate_colors} onChange={(v) => set("alternate_colors", v)} label="Alternate colours" />
                      </div>
                    </div>
                  </Section>

                  <Section title="Experiment">
                    <div className="mb-4 inline-flex rounded-[10px] bg-surface-2 p-1">
                      {(["assisted", "unassisted"] as const).map((m) => (
                        <button
                          key={m}
                          type="button"
                          onClick={() => set("mode", m)}
                          className={`rounded-[7px] px-3.5 py-1.5 text-[13px] capitalize transition-colors ${
                            config.mode === m ? "bg-surface-4 text-ink" : "text-ink-3 hover:text-ink"
                          }`}
                        >
                          {m}
                        </button>
                      ))}
                    </div>
                    <p className="-mt-2 mb-4 text-[12px] leading-relaxed text-ink-4">
                      {config.mode === "assisted"
                        ? "Models receive the list of legal moves in UCI notation."
                        : "Models must find legal moves from the FEN and move history alone."}
                    </p>
                    <div className="grid grid-cols-3 gap-2.5">
                      <Field label="Max invalid tries">
                        <input
                          className="field tabular"
                          inputMode="numeric"
                          value={String(config.max_invalid_attempts)}
                          onChange={(e) => set("max_invalid_attempts", Math.max(1, numOrNull(e.target.value) ?? 3))}
                        />
                      </Field>
                      <Field label="Spend cap (USD)" hint="Blank = none">
                        <input
                          className="field tabular"
                          inputMode="decimal"
                          value={config.max_cost_usd === null ? "" : String(config.max_cost_usd)}
                          onChange={(e) => set("max_cost_usd", numOrNull(e.target.value))}
                        />
                      </Field>
                      <Field label="Seed" hint="Blank = random">
                        <input
                          className="field tabular"
                          inputMode="numeric"
                          value={config.seed === null ? "" : String(config.seed)}
                          onChange={(e) => set("seed", numOrNull(e.target.value))}
                        />
                      </Field>
                    </div>
                    <div className="mt-3">
                      <Field label="Starting FEN" hint="Blank = standard starting position">
                        <input
                          className="field font-mono !text-[12px]"
                          placeholder="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
                          value={config.start_fen ?? ""}
                          onChange={(e) => set("start_fen", e.target.value.trim() || null)}
                        />
                      </Field>
                    </div>
                  </Section>

                  <Section title="Spectator engine" hint="Never visible to competitors">
                    <div className="flex items-center gap-6">
                      <Toggle checked={config.eval_enabled} onChange={(v) => set("eval_enabled", v)} label="Stockfish evaluation" />
                      <label className="flex items-center gap-2 text-[12px] text-ink-3">
                        Depth
                        <input
                          className="field w-16 tabular"
                          inputMode="numeric"
                          disabled={!config.eval_enabled}
                          value={String(config.eval_depth)}
                          onChange={(e) => set("eval_depth", Math.max(1, numOrNull(e.target.value) ?? 12))}
                        />
                      </label>
                    </div>
                  </Section>
                </>
              )}
            </div>

            <footer className="flex items-center gap-3 border-t border-hairline px-6 py-4">
              {submitError && <p className="mr-auto line-clamp-2 text-[12px] text-[#f1b3a5]">{submitError}</p>}
              <div className="ml-auto flex gap-2">
                <button type="button" onClick={close} className="h-10 rounded-[10px] px-4 text-[13px] text-ink-3 hover:bg-surface-3 hover:text-ink">
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={submit}
                  disabled={!canSubmit}
                  className="h-10 rounded-[10px] bg-ink px-5 text-[13px] font-semibold text-[#151515] transition-colors hover:bg-white disabled:opacity-40"
                >
                  {submitting ? "Starting…" : "Start match"}
                </button>
              </div>
            </footer>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
