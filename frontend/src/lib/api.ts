import type { AgentInfo, HealthResponse, MatchConfig, MatchListItem, MatchState } from "./types";

export const API_URL: string = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
export const WS_URL: string = API_URL.replace(/^http/, "ws");

let memorySession: string | null = null;

export function sessionToken(): string {
  if (memorySession) return memorySession;
  const stored = localStorage.getItem("modelmate-session");
  memorySession = stored && /^[a-f0-9]{64}$/.test(stored)
    ? stored : (crypto.randomUUID() + crypto.randomUUID()).replaceAll("-", "");
  localStorage.setItem("modelmate-session", memorySession);
  return memorySession;
}

export interface ProviderCredentials {
  api_key: string;
  input_price_per_mtok: number;
  output_price_per_mtok: number;
}

export type Credentials = Partial<Record<"openai" | "anthropic", ProviderCredentials>>;

export async function downloadPrivate(url: string): Promise<void> {
  try {
    const response = await fetch(url, { headers: { "X-ModelMate-Session": sessionToken() }, cache: "no-store" });
    if (!response.ok) throw new Error("Download unavailable. The match may be private or the server restarted.");
    const blobUrl = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = blobUrl;
    link.download = response.headers.get("Content-Disposition")?.match(/filename="?([^";]+)/)?.[1]
      ?? `modelmate.${url.split(".").pop() ?? "pgn"}`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
  } catch (error) {
    window.alert(error instanceof Error ? error.message : "Download failed");
  }
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", "X-ModelMate-Session": sessionToken(), ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object" && "detail" in body) {
        const d = (body as { detail: unknown }).detail;
        detail = typeof d === "string" ? d : JSON.stringify(d);
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail || `HTTP ${res.status}`, res.status);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  agents: () => request<AgentInfo[]>("/api/agents"),
  defaults: () => request<MatchConfig>("/api/config/defaults"),
  listMatches: (publicOnly = false) => request<MatchListItem[]>(`/api/matches?public_only=${publicOnly}`),
  getMatch: (id: string) => request<MatchState>(`/api/matches/${id}`),
  createMatch: (config: Partial<MatchConfig>, credentials: Credentials = {}) =>
    request<MatchState>("/api/matches", { method: "POST", body: JSON.stringify({ ...config, credentials }) }),
  visibility: (id: string, isPublic: boolean) => request<MatchState>(`/api/matches/${id}/visibility`, {
    method: "POST", body: JSON.stringify({ public: isPublic }),
  }),
  pause: (id: string) => request<MatchState>(`/api/matches/${id}/pause`, { method: "POST" }),
  resume: (id: string) => request<MatchState>(`/api/matches/${id}/resume`, { method: "POST" }),
  stop: (id: string) => request<MatchState>(`/api/matches/${id}/stop`, { method: "POST" }),
  /** Returns null when there is no active match (404). */
  active: async (): Promise<MatchState | null> => {
    try {
      return await request<MatchState>("/api/matches/active");
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  leaderboard: () => request<unknown>("/api/analytics/leaderboard"),
  summary: () => request<unknown>("/api/analytics/summary"),
};

export const matchPgnUrl = (id: string) => `${API_URL}/api/matches/${id}/pgn`;
export const gamePgnUrl = (id: string) => `${API_URL}/api/games/${id}/pgn`;
export const exportUrl = (fmt: "csv" | "json") => `${API_URL}/api/export/games.${fmt}`;
