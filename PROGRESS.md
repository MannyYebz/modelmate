# Progress log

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
