# ModelMate — Frontend

Next.js (App Router, TypeScript) spectator UI for the ModelMate AI chess arena.

## Run (dev)

```powershell
cd frontend
npm install
copy .env.example .env.local   # optional; defaults to http://localhost:8000
npm run dev                    # http://localhost:3000
```

Production: `npm run build && npm start` (port 3000). Docker: `docker build -t modelmate-frontend --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 .`

## Structure

| Path | Role |
|---|---|
| `src/lib/types.ts` | Wire types, copied verbatim from `docs/API_CONTRACT.md` |
| `src/lib/api.ts` | REST client (`NEXT_PUBLIC_API_URL`) |
| `src/lib/useMatchSocket.ts` | WebSocket hook: replaces state on every `state` message, surfaces `move` / `invalid_move` cues, reconnects with backoff |
| `src/lib/chess.ts` | Presentation helpers (eval formatting, clocks, material). Not authoritative — the backend owns game state |
| `src/components/Arena.tsx` | Main live view (3-column desktop, stacked mobile) |
| `src/components/{Board,EvalBar,EvalGraph,PlayerCard,MoveList,Controls,MatchConfigDialog,ThinkingIndicator,CapturedPieces}.tsx` | UI building blocks |
| `src/components/Analytics.tsx` | `/analytics` leaderboard, move quality, terminations, recent games |

Keyboard: ← / → step through moves, Home / End jump, `f` flips the board.

Fonts (Fraunces, Inter, JetBrains Mono) are self-hosted from `@fontsource-variable/*` via `next/font/local`, so builds need no access to Google Fonts.
