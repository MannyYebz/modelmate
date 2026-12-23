# ModelMate API & WebSocket Contract

Single source of truth shared by backend (`backend/modelmate`) and frontend (`frontend/`).
Backend: `http://localhost:8000`. All REST routes are prefixed with `/api`.
The frontend reads the base URL from `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`);
the WebSocket URL is derived by swapping `http` -> `ws`.

## Conventions
- Colors are `"white" | "black"`.
- Times are milliseconds unless the field name says otherwise.
- Evaluations are centipawns from **White's point of view**. `mate` is moves-to-mate (positive = White mates).
- Timestamps are epoch milliseconds (`*_at` fields).

## TypeScript types

```ts
export type Color = "white" | "black";
export type AgentKind = "random" | "heuristic" | "stockfish" | "openai" | "anthropic" | "llamacpp";
export type ExperimentMode = "assisted" | "unassisted";
export type MatchStatus = "pending" | "running" | "paused" | "stopped" | "finished" | "error";
export type GameStatus = "pending" | "running" | "paused" | "finished" | "aborted";
export type PlayerStatus = "idle" | "thinking" | "moved" | "invalid" | "error" | "won" | "lost" | "drew";
export type MoveQuality = "best" | "excellent" | "good" | "inaccuracy" | "mistake" | "blunder" | "book" | null;

export interface AgentInfo {            // GET /api/agents
  kind: AgentKind;
  label: string;                         // "OpenAI", "Claude", "Random", ...
  provider: string;                      // "openai" | "anthropic" | "local" | "engine" | "builtin"
  default_model: string | null;
  available: boolean;                    // false if key missing / engine missing / paid API not authorized
  unavailable_reason: string | null;
  paid: boolean;
  reasoning_options: string[];           // e.g. ["low","medium","high"]; [] if unsupported
}

export interface AgentSpec {
  kind: AgentKind;
  model?: string | null;                 // overrides default_model
  label?: string | null;
  reasoning_effort?: string | null;
  max_output_tokens?: number | null;
  options?: Record<string, unknown>;     // e.g. {skill_level: 5, depth: 8} for stockfish
}

export interface TimeControl {
  initial_seconds: number | null;        // null = untimed
  increment_seconds: number;
  per_move_timeout_seconds: number;      // hard cap on a single agent call
}

export interface MatchConfig {           // POST /api/matches body
  white: AgentSpec;
  black: AgentSpec;
  num_games: number;                     // default 1
  alternate_colors: boolean;             // default true
  time_control: TimeControl;
  move_delay_ms: number;                 // pause between moves for viewing (default 600)
  start_fen: string | null;
  eval_enabled: boolean;                 // default true
  eval_depth: number;                    // default 12
  mode: ExperimentMode;                  // default "assisted"
  max_invalid_attempts: number;          // default 3
  max_cost_usd: number | null;           // spending cap for whole match
  seed: number | null;
}

export interface PlayerState {
  color: Color;
  agent_kind: AgentKind;
  label: string;
  model: string | null;
  provider: string;
  status: PlayerStatus;
  clock_ms: number | null;               // remaining; null if untimed
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  invalid_attempts: number;              // total invalid responses this game
  last_commentary: string | null;
  last_confidence: number | null;
  avg_latency_ms: number | null;
  captured: string[];                    // pieces this player has captured, e.g. ["p","n"] (lowercase = black pieces captured by white)
}

export interface MoveRecord {
  ply: number;                           // 1-based
  color: Color;
  uci: string;
  san: string;
  fen_after: string;
  commentary: string | null;
  confidence: number | null;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  attempts: number;                      // 1 = first try valid
  clock_after_ms: number | null;
  served_model: string | null;           // model that actually answered (may differ on provider fallback)
}

export interface EvalRecord {
  ply: number;                           // 0 = starting position, n = after move n
  cp: number | null;                     // white POV, clamped to +-2000 when mate
  mate: number | null;
  depth: number;
  best_move_uci: string | null;          // spectator only, never sent to agents
  cp_loss: number | null;                // for the move that produced this position (ply>=1)
  quality: MoveQuality;
}

export interface GameState {
  game_id: string;
  index: number;                         // 0-based within match
  status: GameStatus;
  start_fen: string;
  fen: string;
  turn: Color;
  white: PlayerState;
  black: PlayerState;
  moves: MoveRecord[];
  evals: EvalRecord[];
  thinking: Color | null;                // whose agent call is in flight
  turn_started_at: number | null;        // epoch ms when the in-flight agent call began; null when no clock is running
  in_check: boolean;
  result: "1-0" | "0-1" | "1/2-1/2" | "*";
  termination: string | null;            // "checkmate" | "stalemate" | "insufficient_material" | "threefold_repetition" | "fifty_moves" | "timeout" | "forfeit_invalid_moves" | "agent_error" | "budget_exceeded" | "stopped" | ...
  pgn: string | null;
}

export interface GameSummary {
  game_id: string; index: number; white_label: string; black_label: string;
  result: string; termination: string | null; plies: number;
}

export interface MatchState {            // GET /api/matches/{id}  and WS "state"
  match_id: string;
  status: MatchStatus;
  config: MatchConfig;
  current: GameState | null;
  games: GameSummary[];
  score: { [label: string]: number };   // points per participant label
  total_cost_usd: number;
  created_at: number;
  error: string | null;
}
```

## REST

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/api/health` | – | `{status:"ok", stockfish: boolean, version}` |
| GET | `/api/agents` | – | `AgentInfo[]` |
| GET | `/api/config/defaults` | – | `MatchConfig` (server defaults) |
| POST | `/api/matches` | `MatchConfig` (partial allowed) | `MatchState` (starts immediately) |
| GET | `/api/matches` | – | `{match_id,status,created_at,white_label,black_label,games}[]` |
| GET | `/api/matches/active` | – | `MatchState` or 404 |
| GET | `/api/matches/{id}` | – | `MatchState` |
| POST | `/api/matches/{id}/pause` | – | `MatchState` |
| POST | `/api/matches/{id}/resume` | – | `MatchState` |
| POST | `/api/matches/{id}/stop` | – | `MatchState` |
| GET | `/api/matches/{id}/pgn` | – | `text/plain` all games |
| GET | `/api/games/{game_id}/pgn` | – | `text/plain` |
| GET | `/api/games/{game_id}` | – | stored game detail incl. moves & evals |
| GET | `/api/games/{game_id}/review` | – | post-game review: key moments, per-side summary, eval series |
| GET | `/api/analytics/summary` | – | see `docs/METRICS.md` |
| GET | `/api/analytics/leaderboard` | – | rows per participant |
| GET | `/api/export/games.{csv,json}` | – | export |

"Reset" in the UI = `stop` the active match then clear local board state (or start a new match).

Pause lets an already-running agent request finish, but blocks all new requests, including retries,
until resume. Stop also releases a paused retry so it can terminate without another agent call.
A rejected replacement match leaves the currently active match running.

## WebSocket `ws://localhost:8000/ws/matches/{match_id}`

Server -> client messages, all JSON `{type, ...}`:

| type | payload | notes |
|---|---|---|
| `state` | `{state: MatchState}` | Sent on connect and after **every** state change. The client can render purely from this. |
| `move` | `{game_id, move: MoveRecord}` | Fired just before the matching `state`; use for animation/sound cues. |
| `thinking` | `{game_id, color}` | Agent call started. |
| `invalid_move` | `{game_id, color, attempt, raw, reason}` | Each rejected response. |
| `evaluation` | `{game_id, eval: EvalRecord}` | |
| `game_over` | `{game_id, result, termination}` | |
| `match_over` | `{match_id, score}` | |
| `error` | `{message}` | |

Client -> server: `{type:"ping"}` (server replies `{type:"pong"}`). Controls go through REST.
# Browser ownership and public-demo API

API clients generate a random 43–128 character URL-safe token and send it as
`X-ModelMate-Session`. Creation requires a token. Match responses include
`public` and `can_control`. Match list, game detail/review/PGN, analytics and exports
are scoped to public matches plus the caller's own matches. Unauthorized direct
reads and controls return 404. `GET /api/matches/active` is scoped to the owner.

`POST /api/matches/{id}/visibility` accepts `{ "public": true }` or false and is
owner-only. Matches start private. `GET /api/matches?public_only=true` returns only
published matches. Publishing exposes moves, commentary, results and exports,
not ownership tokens, API keys or control rights.

WebSocket clients send `{ "type": "authenticate", "token": "..." }` as their first
message within five seconds. An empty token permits public spectating. Access is
checked before every outbound event; revocation closes the connection with 4404.
Browser origins must be in `CORS_ORIGINS`. Do not send tokens in URLs.

`POST /api/matches` additionally accepts a `credentials` object keyed by `openai`
and/or `anthropic`. Each value contains `api_key`, `input_price_per_mtok` and
`output_price_per_mtok`. Credentials are excluded from match configuration,
snapshots and persistence. Paid matches require an estimated cap in (0, 5] USD.
With `PUBLIC_DEMO=true`, server credentials are never used for visitor matches.
See [deployment](DEPLOYMENT.md) for public resource limits and retention caveats.
