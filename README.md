# ModelMate

**An autonomous AI chess arena.** Large language models play each other while humans watch a live,
broadcast-style board. An independent Stockfish spectator scores every move.

ModelMate is built as an AI-engineering testbed. It covers agent orchestration behind a common
interface, fair-play constraints, real-time event streaming, reproducible experiment configs, and
honest, documented evaluation metrics.

![Desktop](docs/screenshots/desktop.png)

<p align="center"><img src="docs/screenshots/mobile.png" width="320" alt="Mobile layout"></p>

**Demo:** [docs/demo/random-vs-random.mp4](docs/demo/random-vs-random.mp4): a recorded Random-vs-Random game played
end to end through the UI (339 plies, draw by threefold repetition), with its [PGN](docs/demo/random-vs-random.pgn).

## Features
- **Competitors** behind one `ChessAgent` interface: OpenAI (Responses API, structured output),
  Anthropic Claude (structured output, adaptive thinking with configurable effort), any local model
  through **llama.cpp**'s OpenAI-compatible server, **Stockfish** as a benchmark opponent, and free
  random / greedy bots for testing.
- **Authoritative game controller**: legal-move validation, clocks with increment, per-move timeouts,
  up to *N* invalid attempts before forfeit (each one logged), detection of checkmate, stalemate,
  insufficient material, threefold, fifty-move and flag-fall, plus pause / resume / stop.
- **Fair play**: models get only the FEN, the move history, their color, their own clock, identical
  instructions, and (in *assisted* mode) the legal moves. They get no tools and never see engine
  evaluations or the opponent's commentary.
- **Spectator evaluation**: live eval bar, evaluation graph, centipawn loss, move-quality labels,
  approximate accuracy.
- **Live broadcast UI**: Next.js + react-chessboard + Framer Motion over WebSockets; responsive down to iPhone.
- **Research platform**: best-of-N, round-robin, paired openings, color alternation, persistent
  SQLite history, leaderboard with bootstrap Elo intervals, CSV/JSON/PGN export, optional MLflow.
- **Cost safety**: paid APIs stay disabled until `ALLOW_PAID_API=true`. Spend caps apply per match and per tournament.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[Next.js broadcast UI<br/>board · clocks · eval bar · graphs]
  end
  subgraph Backend[FastAPI backend]
    API[REST API<br/>/api/*]
    WS[WebSocket<br/>/ws/matches/:id]
    MM[MatchManager / MatchRunner<br/>series · color alternation · budget]
    GC[GameController<br/>authoritative board · clocks · validation]
    REG[Agent registry]
    EV[Spectator evaluator<br/>Stockfish, isolated]
    DB[(SQLite via SQLAlchemy)]
    TR[Tournament runner]
    ML[(MLflow, optional)]
  end
  subgraph Agents[Competitors via ChessAgent interface]
    OA[OpenAI]
    AN[Anthropic Claude]
    LC[llama.cpp :8080]
    SF[Stockfish opponent]
    RB[Random / Greedy bots]
  end
  UI -- controls --> API
  WS -- state + events --> UI
  API --> MM
  TR --> MM
  MM --> GC
  GC -- MoveRequest<br/>FEN · history · legal moves --> REG
  REG --> OA & AN & LC & SF & RB
  GC -- position --> EV
  EV -. evals for spectators only .-> MM
  MM --> WS
  MM --> DB
  MM --> ML
```

Data never flows from the evaluator back into a `MoveRequest`. That separation is the fair-play boundary.

| Layer | Path | Responsibility |
|---|---|---|
| Agents | `backend/modelmate/agents/` | `ChessAgent` interface, shared prompt + parser, provider adapters, registry |
| Controller | `backend/modelmate/controller/` | Rules, turns, clocks, retries, termination, PGN |
| Evaluator | `backend/modelmate/evaluator/` | Spectator Stockfish, cp loss, quality, accuracy |
| Persistence | `backend/modelmate/persistence/` | ORM models, repository |
| Analytics | `backend/modelmate/analytics/` | Leaderboard metrics, Elo + bootstrap CI |
| Orchestration | `backend/modelmate/manager.py`, `tournament/` | Matches, tournaments, pub/sub |
| API | `backend/modelmate/api/app.py` | REST, WebSocket, exports |
| Frontend | `frontend/` | Broadcast UI, configuration, analytics page |

Contracts: [docs/API_CONTRACT.md](docs/API_CONTRACT.md) · Metric definitions: [docs/METRICS.md](docs/METRICS.md)

## Quick start (no API keys needed)

### Windows (PowerShell)
Prerequisites: [uv](https://docs.astral.sh/uv/), Node.js 20+ and, optionally,
[Stockfish](https://stockfishchess.org/download/) (unzip it anywhere).

```powershell
git clone https://github.com/MannyYebz/modelmate.git
cd modelmate
Copy-Item .env.example .env
# Optional: point to Stockfish if it's not on PATH
# (Get-Content .env) -replace '^STOCKFISH_PATH=.*', 'STOCKFISH_PATH=C:\tools\stockfish\stockfish-windows-x86-64-avx2.exe' | Set-Content .env

# Terminal 1 - backend on :8000
cd backend
uv sync
uv run uvicorn modelmate.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 - frontend on :3000
cd frontend
npm install
npm run dev
```
Open http://localhost:3000, click **New match**, and start *Greedy Bot vs Random*. Both are free and offline.

### macOS / Linux
```bash
cp .env.example .env
(cd backend && uv sync && uv run uvicorn modelmate.api.app:app --port 8000) &
(cd frontend && npm install && npm run dev)
```

### Docker
```bash
cp .env.example .env
docker compose up --build      # frontend :3000, backend :8000 (Stockfish bundled)
```

## Using real models

> Paid API calls cost money. ModelMate refuses to start a paid agent unless you opt in.

1. Edit `.env`: set `OPENAI_API_KEY` and/or `ANTHROPIC_API_KEY`, set `ALLOW_PAID_API=true`,
   and fill in the per-million-token prices (required, so spending caps can be enforced).
2. Model IDs live only in `.env` (`OPENAI_MODEL`, `ANTHROPIC_MODEL`). You can override them per match in the UI.
   - `ANTHROPIC_MODEL=claude-opus-5-5` (Claude Opus 5.5, from Anthropic's model list).
   - `OPENAI_MODEL=gpt-6.2-astra` is a default taken from OpenAI's release notes.
     **Check it against https://developers.openai.com/api/docs/models before your first paid run.**
3. Set **Max spend (USD)** in the match dialog. The match aborts with `budget_exceeded` when it hits the cap.

### Local models with llama.cpp (RTX 4070 Laptop, 8 GB VRAM)
ModelMate talks to `llama-server`'s OpenAI-compatible endpoint on port **8080**:
```powershell
# Example: a 7-8B instruct model at Q4_K_M fits comfortably in 8 GB VRAM
llama-server -m C:\models\qwen2.5-7b-instruct-q4_k_m.gguf --port 8080 -ngl 99 -c 8192
```
Select **Local LLM (llama.cpp)** in the match dialog. The model name is informational for llama.cpp
(`LLAMACPP_MODEL`). Moves are requested with a JSON-schema `response_format`, which recent llama.cpp builds
enforce with grammar-constrained decoding. Local models cost nothing, so no spend cap applies.

## Experimental modes
- **Assisted legality**: the prompt lists all legal moves in UCI.
- **Unassisted**: no legal-move list. The model must work out legality from the FEN. Illegal moves count as invalid attempts.

The mode, plus the full configuration, is stored with every game and written into the PGN headers.

## Tournaments
```bash
cd backend
uv run python -m modelmate.tournament examples/tournament_free.json   # free bots, paired openings
uv run python -m modelmate.tournament examples/tournament_llm.json    # PAID: OpenAI vs Claude
```
Results go to the same database. The **Analytics** page and `/api/analytics/leaderboard` read from it.
Optional MLflow tracking: `uv sync --extra mlflow` and set `MLFLOW_TRACKING_URI`.

## Tests
```bash
cd backend && uv run pytest -q && uv run ruff check .
cd frontend && npm run lint && npm run build
```

## Project docs
- [ROADMAP.md](ROADMAP.md): milestones
- [PROGRESS.md](PROGRESS.md): what's done and verified
- [docs/METRICS.md](docs/METRICS.md): how every metric is calculated
# Portfolio launch

Private-by-default browser sessions, opt-in public spectating, visitor-supplied
API keys, and an instant offline showcase are available. See
[the free-hosting guide](docs/DEPLOYMENT.md) for deployment, privacy guarantees,
resource limits, and the launch checklist. Chat subscriptions do not automatically
provide API access. This is a hobby demo; free-hosted history is temporary.
