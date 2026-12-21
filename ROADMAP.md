# ModelMate Roadmap

## Milestone 1: Working MVP ✅
Repository, chess controller, random + greedy agents, live animated board, WebSockets, move history,
start/pause/resume/reset, termination detection, PGN export, autonomous games, browser + mobile verification.

## Milestone 2: Real AI competitors ✅ (code complete; live paid runs pending authorisation)
OpenAI (Responses API + strict JSON schema), Anthropic (structured outputs, effort), llama.cpp,
structured move validation, error recovery and retries, token accounting, spending limits.

## Milestone 3: Independent evaluation ✅ (core)
Spectator Stockfish, live eval bar, eval history graph, cp loss, quality labels, approximate accuracy.
- [x] Post-game review API (`/api/games/{id}/review`): key moments, per-side summary
- [ ] Dedicated post-game review screen in the UI

## Milestone 4: Research platform 🚧
- [x] Round-robin and best-of-N tournaments (CLI), paired openings, color alternation
- [x] Persistent analytics, leaderboard, Elo with bootstrap CIs, CSV/JSON/PGN export
- [x] Optional MLflow logging per game
- [ ] Tournament creation and live view from the UI
- [ ] Experiment manifests (config hash + git SHA + prompt version) for exact reproduction
- [ ] Postgres option and Alembic migrations

## Later
- Prompt variants as a tracked experimental factor (e.g. with/without move history in SAN)
- Per-move "thinking budget" sweeps (reasoning effort vs. ACPL vs. cost)
- Opening-book diversity from an ECO set; Chess960 starts to reduce memorisation effects
- Human-vs-model mode; spectator chat
