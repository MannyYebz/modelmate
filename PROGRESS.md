# Progress log

## 2026-12-23: Portfolio demo deployed

### Current status
- Website: https://modelmate-xfqx.onrender.com
- Backend: https://modelmate-api.onrender.com
- Repository: https://github.com/MannyYebz/modelmate
- Latest published code commit: `40ce1fafd47382d6c74c5d1de56ee48fe956b9b7`.
- GitHub CI passed backend tests/lint, frontend lint, standalone and static-export
  builds, and Docker Compose build:
  https://github.com/MannyYebz/modelmate/actions/runs/51446884823
- Local final tests: 92 passed, 2 skipped because Stockfish was unavailable locally.
- User confirmed the deployed app is working. Agent could not independently reach
  either live URL: web fetch was unavailable, shell DNS failed, and the Windows
  browser-control helper could not start. Do not represent live UI checks as completed.

### User decisions and deployment
- Personal portfolio aimed at recruiters; visitors can watch and run matches.
- Matches private by default, with an owner-controlled option to make them public.
- Visitors supply their own API keys. No paid live provider tests were performed.
- Hosting uses Render's free tier with no custom domain.
- Deployment uses the Blueprint from `render.yaml` on `main`.
- User confirmed backend displays Docker / Free. Frontend is a static site.
- User changed backend `CORS_ORIGINS` to `https://modelmate-xfqx.onrender.com` and
  frontend `NEXT_PUBLIC_API_URL` to `https://modelmate-api.onrender.com`, then rebuilt.
- Free backend sleeps and SQLite history is temporary. Static showcase works without
  backend availability. Do not upgrade plans or incur charges without authorization.

### Implemented in the latest commit
- Anonymous browser ownership, private REST/game/review/export/analytics access,
  authenticated WebSocket reads, public spectator mode, and visibility revocation.
- Independent visitor matches, owner-only controls, public links and a match lobby.
- Per-match visitor credentials excluded from persisted configuration; provider
  clients close and clear key references. Paid usage requires consent in the UI.
- Bounded public-demo resources and disabled arbitrary local model endpoints.
- Real seeded free-bot showcase replay, portfolio introduction, Render Blueprint,
  static-export CI build, and deployment/privacy documentation.
- Earlier global-single-match decision below is historical: API matches are now
  scoped by browser owner. Public demo permits two simultaneous matches globally.

### Resume next time
1. Ask whether the live incognito privacy check was completed; it is still unverified.
   Create a private match in browser A; browser B must not see/access it. Publish
   from A and open the public link in B. B must not control it. Make private again
   and verify B loses access. Check simultaneous visitor matches as well.
2. Inspect desktop/mobile live UI when browser tooling is available.
3. Offer to add the live website URL to GitHub About and README for recruiters.
   These live-link updates have NOT been performed yet.
4. No GitHub release/tag has been created. No custom domain or paid hosting selected.

### Continuation notes
- Read `docs/DEPLOYMENT.md` for settings, guarantees, limitations and launch checks.
- Work is paused after deployment; the next session starts with the outstanding
  live privacy and visual checks above.

## 2026-12-21: Milestones 1–3 delivered, Milestone 4 core

### Verified
| Area | Verification |
|---|---|
| Backend tests | `uv run pytest`: **59 passed**; `ruff check`: clean |
| Frontend | `npm run lint` and `npm run build`: zero errors (strict TS) |
| End-to-end (browser) | Playwright drove the real UI: New match → Start, Pause → Resume (backend status confirmed), game ran autonomously to **checkmate (1-0, 39 plies)**, result banner shown |
| Mobile | iPhone 13 emulation: board-first layout, cards above/below, `scrollWidth == innerWidth` (no horizontal scroll) |
| Spectator engine | Stockfish 16 live eval bar, eval graph, cp loss and quality labels in the move list |
| Tournament CLI | `examples/tournament_free.json`: round-robin with paired openings, 12 games, persisted, leaderboard updated |
| llama.cpp path | Adapter exercised over real HTTP against a **stand-in** OpenAI-compatible server on :8080: illegal first answer → retry with feedback → accepted move; tokens recorded. The stand-in game was deleted from the DB so it can't be mistaken for a real model result |
| LLM adapters | OpenAI and Anthropic request shapes, parsing, refusals and cost estimates tested with mocked SDK clients |

### Not yet verified
- **No paid API calls have been made.** OpenAI and Anthropic live runs need keys, `ALLOW_PAID_API=true`
  and the user's authorisation.
- The OpenAI default model ID (`gpt-6.2-astra`) came from OpenAI release notes via web search. The official
  models page was unreachable from the build sandbox, so verify it before the first paid run.
- `docker compose build` wasn't run (no Docker daemon in the build environment). It runs in CI.
- Not run against a real llama.cpp model.

### Decisions
- One live match at a time. Starting a new match stops the previous one.
- Pause takes effect between moves. An in-flight API call finishes (and is charged to the clock); only then does the game pause.
- SAN answers are accepted as a lenient fallback, and the normalisation is recorded on the move.
- Spending cap is checked before every agent call; tokens with no configured price disable the paid agent.
- The Anthropic adapter enables server-side refusal fallback (`ANTHROPIC_REFUSAL_FALLBACK=true`), and every
  move records `served_model`. Set it to `false` for strict single-model benchmarking.
