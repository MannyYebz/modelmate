import type { AgentInfo, HealthResponse, MatchConfig, MatchListItem, MatchState } from "./types";

export const API_URL: string = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
export const WS_URL: string = API_URL.replace(/^http/, "ws");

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
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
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
  listMatches: () => request<MatchListItem[]>("/api/matches"),
  getMatch: (id: string) => request<MatchState>(`/api/matches/${id}`),
  createMatch: (config: Partial<MatchConfig>) =>
    request<MatchState>("/api/matches", { method: "POST", body: JSON.stringify(config) }),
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
