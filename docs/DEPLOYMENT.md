# Deployment

The public demo uses a Next.js project, a separate FastAPI project, and a dedicated Neon PostgreSQL database. FastAPI streams progress over SSE. Vercel Queues runs analyses independently of the browser connection, and PostgreSQL stores checkpoints and session history. The seeded workflow uses no provider credentials. [Public production demo](https://querypilot-ai-blond.vercel.app) · [API readiness](https://querypilot-ai-api.vercel.app/api/health)

## Vercel frontend

1. Import the GitHub repository and set **Root Directory** to `frontend` and **Framework** to Next.js. Use Node.js 24 and `npm ci`.
2. Set `NEXT_PUBLIC_REPLAY_ONLY=false` and `NEXT_PUBLIC_API_ORIGIN` to the production HTTPS backend origin. Set the matching `QP_BROWSER_ORIGINS` on the backend. The browser connects directly to the SSE endpoint.
3. Set `NEXT_PUBLIC_GITHUB_URL` to the published repository. For a standalone recorded gallery, set `NEXT_PUBLIC_REPLAY_ONLY=true`.

A self-hosted Next.js process can also proxy `/api` by setting `QP_BACKEND_ORIGIN` at build time. The Vercel build only needs the frontend directory and its public assets.

## Vercel FastAPI backend

Use a dedicated PostgreSQL instance supporting owner-managed roles and TLS. Run the bootstrap once from a trusted job or workstation with the database owner credentials and the two new role passwords. Use only reader and state credentials in the application service. Choose URL-safe generated passwords or percent-encode URL credentials.

Create a separate Vercel project with the **FastAPI** framework at the repository root. `pyproject.toml` identifies the API entrypoint and private queue subscriber. `vercel.json` sets the region and API function duration. Use the direct PostgreSQL endpoint in the same region for both runtime roles. Store their DSNs as sensitive production variables and keep the owner DSN with the bootstrap job.

Set `QP_QUEUE_ENABLED=true`, `QP_PUBLIC_DEMO=true`, `QP_LIVE_ENABLED=false`, and `QP_ENABLE_SQL=false`. The Vercel Queue SDK uses the deployment's OIDC identity. The subscriber claims each dispatch in PostgreSQL, and a duplicate delivery checks the saved result or checkpoint before doing work. Session access expires after `QP_RETENTION_HOURS`; queued workers prune expired records during processing.

## API settings

| Environment variable | Hosted API value |
| --- | --- |
| `QP_ENVIRONMENT` | `production` |
| `QP_DATABASE_URL` | `postgresql+psycopg://` DSN for the restricted analytics role, with TLS |
| `QP_STATE_URL` | `postgresql+psycopg://` DSN for the private checkpoint role, with TLS |
| `QP_BROWSER_ORIGINS` | JSON list of exact HTTPS frontend origins |
| `QP_QUEUE_ENABLED` | `true` for Vercel Queues with PostgreSQL state |
| `QP_PUBLIC_DEMO` | `true` disables the arbitrary SQL playground |
| `QP_ENABLE_SQL` | Enable only on a private deployment |
| `QP_LIVE_ENABLED` | `false` for a seed-only service |
| `QP_LIVE_ACCESS_TOKEN` | Generated access token for a hosted live service |
| `QP_MODELS` | Server-allowed model IDs, provider model names and explicit prices |
| `QP_DAILY_COST_LIMIT_USD` | Per-day reservation ceiling |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` | Set only for enabled providers |
| `QP_REPORT_DATE` / `QP_FISCAL_START_MONTH` | Defaults `2026-01-01` and `1` |
| `QP_ANALYSIS_TIMEOUT` / `QP_STATEMENT_MS` | Defaults `75` seconds and `4500` milliseconds |
| `QP_RETENTION_HOURS` | Default `24` |
| `QP_LANGSMITH_ENABLED` / `LANGSMITH_API_KEY` | Optional stage-only telemetry |

## Containerized FastAPI backend

Build from the repository root with `docker build -f backend/Dockerfile -t querypilot-backend .`. The container listens on port 8000 by default. Run one worker with `QP_QUEUE_ENABLED=false`, use the same restricted database roles, and configure the proxy to stream `text/event-stream` without buffering. Set the request timeout to cover the analysis budget and reconnect window.

## Verification

- Check `/api/health` and inspect `/docs`. The health response checks the approved analytics role can read the seeded orders table.
- Start a seeded question. Verify event delivery before completion, download its evidence, and reopen a clarification from **Recent analyses** after reloading the browser.
- Verify cancel completes promptly and that a request carrying another browser session token receives `404`.
- Validate the public endpoint disables direct SQL and live model access unless explicitly configured.
- Run the load and timeout checks on the actual host before enabling any paid provider.

Run the production browser checks with `QP_E2E_URL` set to the public frontend and `QP_E2E_PUBLIC=true`, then run `npm run test:e2e` in `frontend`.

[Vercel FastAPI runtime](https://vercel.com/docs/frameworks/backend/fastapi) · [Python on Vercel Queues](https://vercel.com/kb/guide/python-and-vercel-queues) · [Next.js deployment and streaming](https://nextjs.org/docs/app/guides/deploying-to-platforms)
