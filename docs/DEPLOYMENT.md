# Deployment

The public replay serves recorded PostgreSQL analyses without an API key or a database login. A separate long-running FastAPI deployment enables fresh queries, server-sent events, and private persistent checkpoints.

The [public production demo](https://querypilot-ai-blond.vercel.app) runs the replay profile on Vercel. The API and PostgreSQL checkpoint lifecycle were verified locally. Hosting the streaming profile requires a separate long-running service and dedicated PostgreSQL.

## Vercel frontend

1. Import the GitHub repository and set **Root Directory** to `frontend` and **Framework** to Next.js. Use Node.js 24 and `npm ci`.
2. Set `NEXT_PUBLIC_REPLAY_ONLY=true` to deploy the recorded demo. Set `NEXT_PUBLIC_GITHUB_URL` to the published repository.
3. For a connected deployment, set `NEXT_PUBLIC_REPLAY_ONLY=false` and `NEXT_PUBLIC_API_ORIGIN` to the HTTPS backend origin. Set the matching `QP_BROWSER_ORIGINS` on the backend. The browser then connects directly to the SSE endpoint.
4. Check the landing page, workspace, replay question selection, schema graph, and evaluation snapshot on the production domain.

A self-hosted Next.js process can also proxy `/api` by setting `QP_BACKEND_ORIGIN` at build time. The Vercel build only needs the frontend directory and its public assets.

## Containerized FastAPI backend

Use a dedicated PostgreSQL instance supporting owner-managed roles and TLS. Run the bootstrap once from a trusted job or workstation with the database owner credentials and the two new role passwords. Use only reader and state credentials in the application service. Choose URL-safe generated passwords or percent-encode URL credentials.

Build the container from the repository root using `docker build -f backend/Dockerfile -t querypilot-backend .`. Start the image with the environment below. The default container listens on port 8000. Use the host's port setting if required, and keep one worker per deployment.

| Environment variable | Hosted API value |
| --- | --- |
| `QP_ENVIRONMENT` | `production` |
| `QP_DATABASE_URL` | `postgresql+psycopg://` DSN for the restricted analytics role, with TLS |
| `QP_STATE_URL` | `postgresql+psycopg://` DSN for the private checkpoint role, with TLS |
| `QP_BROWSER_ORIGINS` | JSON list of exact HTTPS frontend origins |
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

A long-running hosted container is needed for background workflow execution after `POST /api/analysis`. Set the reverse proxy to stream `text/event-stream`, disable buffering on that route, and allow an idle timeout longer than the server heartbeat. The request timeout should cover the analysis budget and reconnect window. Keep provider credentials and the privileged bootstrap DSN in the deployment platform's secrets manager.

## Verification

- Check `/api/health` and inspect `/docs`. The health response checks the approved analytics role can read the seeded orders table.
- Start a seeded question. Verify event delivery before completion, download its evidence, and resume a clarification after a service restart.
- Verify cancel completes promptly and that a request carrying another browser session token receives `404`.
- Validate the public endpoint disables direct SQL and live model access unless explicitly configured.
- Run the load and timeout checks on the actual host before enabling any paid provider.

Platform references. [Next.js deployment and streaming](https://nextjs.org/docs/app/guides/deploying-to-platforms) · [Vercel for GitHub](https://vercel.com/docs/git/vercel-for-github) · [Render FastAPI service](https://render.com/docs/deploy-fastapi)
