# Free portfolio deployment

ModelMate uses two services: a static Next.js export for instant showcase replays,
and a Docker/FastAPI backend for live matches. `render.yaml` declares a free backend
and a free static site, with automatic deployment disabled. No domain or paid API
key is required to try the bot demo.

## Render setup

1. Sign in to Render with GitHub and create a Blueprint from this repository.
2. Confirm the backend plan is **Free** and the frontend is a **Static Site**.
   Do not add a paid database, disk, or payment method for this experiment.
3. Set `NEXT_PUBLIC_API_URL` on the frontend to the backend's full HTTPS URL,
   without a trailing slash. Set backend `CORS_ORIGINS` to the frontend's exact
   HTTPS origin, without a path or trailing slash. If actual assigned URLs differ
   from the proposed names, update these values after creation and rebuild the frontend.
4. Deploy the backend, then the frontend. Keep `PUBLIC_DEMO=true` and run exactly
   one backend process/replica. Do not configure host OpenAI or Anthropic keys.
5. Verify the checklist below before linking the site from GitHub or a resume.

The frontend API URL is embedded at build time. Changing it requires rebuilding.
For local static export: `STATIC_EXPORT=true npm run build` (POSIX shell), then
serve `frontend/out` with a static HTTP server. Normal Docker Compose development
continues to use the Next.js standalone build.

## Privacy and credentials

The browser generates an opaque ownership token using Web Crypto and saves it in
localStorage. HTTP requests send `X-ModelMate-Session`; WebSockets send the token
in the first message, never the URL. The backend stores only a SHA-256 digest as
the owner. This is anonymous browser ownership, not an account or recoverable login.
Clearing browser storage loses private-match access. Do not share the ownership token.

Every API-created match starts private. Only its owner can control it or change
visibility. Public spectators can read its state, commentary, games, reviews and
exports but cannot pause, stop, or publish it. Making it private again removes
future access and disconnects spectators; previously downloaded copies cannot be
recalled. Analytics and bulk exports include only public matches and the viewer's
own matches. Old matches without access records remain hidden rather than becoming public.

Visitor API keys are supplied per match, never placed in match configuration or
browser storage, and are used only in per-match SDK clients. Clients are closed and
their key references cleared at completion. Keys necessarily pass through server
memory; this is not end-to-end key secrecy or a promise of secure memory erasure.
Do not enable SDK HTTP debug logging, request-body capture or third-party session
recording. Use HTTPS and dedicated low-limit provider keys. Users explicitly
consent to their own provider charges and supply current input/output token prices.
ModelMate's cost cap is an estimate checked between requests; a request can exceed
the remaining cap, and provider billing may differ. Configure provider-side limits too.

## Free-tier tradeoffs and limits

- Static showcase content does not need the backend and remains available while it sleeps.
- Live startup can take around a minute. Local SQLite history disappears on restarts,
  idle spin-down and redeployments. Download PGNs before leaving; this is not archival hosting.
- At most two matches run at once, one per anonymous browser, with a 15-minute
  lifetime and 200 retained matches per process. New sessions do not bypass the global cap.
- Matches are bounded to two games, 300 plies per game, three invalid attempts,
  60 seconds per move, evaluation depth 10, and 4096 output tokens per request.
- Visitor-defined local endpoints and arbitrary agent options are disabled to
  prevent requests to internal services or uncontrolled engine resource use.
- This is a small hobby demo, not a hardened multi-tenant service. Global limits
  bound resource use but do not prevent deliberate denial of service. Add verified
  accounts, IP rate limits and durable storage before wider promotion.
- Render may suspend free services when quotas are exhausted. Keep billing disabled
  rather than accepting overage charges. Recheck platform terms before deployment.

## Launch checks

- Open the static site with the backend stopped: play and scrub the saved replay.
- Create a free match in browser A; browser B must not see or open it, including
  its WebSocket, PGN, game review, analytics and JSON/CSV exports.
- Create a separate match in B; A's match must continue independently.
- Publish A's match and open its share link in B; viewing works, controls do not.
- Make A's match private again; B loses API and live-feed access.
- Stop a match and verify another can start; refresh A and verify ownership survives.
- Use mocked providers for automated key-isolation tests. Do not run paid smoke
  tests without explicit spending authorization.
- Confirm CI passes backend tests/lint, frontend lint, standalone/static builds,
  and Docker build. Inspect mobile and desktop layouts before launch.

References: [Render free services](https://render.com/docs/free),
[Render static Next.js hosting](https://render.com/docs/deploy-nextjs-app),
[Blueprint specification](https://render.com/docs/blueprint-spec).
