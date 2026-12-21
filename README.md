# QueryPilot AI

QueryPilot AI runs read-only SQL against a fictional retailer's PostgreSQL database. Each report shows the SQL, parameters, and result rows behind its figures.

Try a fresh query on the public dataset, watch its progress, or pick up a paused run from **Recent analyses** in the same browser. The demo works without an account or model API key.

[Open the live demo](https://querypilot-ai-blond.vercel.app/workspace) · *Ctrl-click (Windows/Linux) or Command-click (macOS) to open README links in a new tab.*

## 60-second live walkthrough

![Captioned recording of a fresh seeded analysis, live activity steps, and a paused analysis resumed after reloading](screenshots/live-demo-walkthrough.gif)

[Download the MP4](screenshots/live-demo-walkthrough.mp4?raw=1)

## What it does

- Runs analyses over 66,000 orders, 120,742 order lines, and 320,843 web sessions. The catalog fixes the definitions for metrics such as net revenue, conversion, and retention.
- Streams progress as the workflow plans, validates, and runs queries. It can pause for clarification or query approval and resume from a saved checkpoint.
- Lets you inspect the schema, pin results to a private dashboard, and export data as CSV, SQL, Markdown, PDF, or an interactive chart.
- Includes a SQL playground in local deployments. OpenAI, Anthropic, and Google providers are optional for model-assisted planning and query repair.

![QueryPilot AI analysis workspace showing the seeded monthly revenue report](screenshots/workspace.png)

[Evaluation dashboard data](evaluations/results.json) · [Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md)

## Start locally

Docker Desktop or Docker Engine with Compose is the quickest setup. From the repository root:

```sh
docker compose up --build
```

Open the [workspace on port 3000](http://localhost:3000/workspace) and the [OpenAPI documentation on port 8000](http://localhost:8000/docs). Compose waits for PostgreSQL, applies migrations, and seeds the data before launching FastAPI. The local setup includes the SQL playground and uses the restricted PostgreSQL reader. To override settings, copy [.env.example](.env.example) to `.env` before starting Compose.

For a native Python 3.12 and Node.js 24 setup, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and provision a dedicated PostgreSQL database named `querypilot`. Set the three bootstrap variables and the reader and state URLs from [.env.example](.env.example). Run from the repository root with `backend` in `PYTHONPATH`.

```sh
uv sync --locked
PYTHONPATH=backend uv run --locked python -m app.database.bootstrap
PYTHONPATH=backend uv run --locked python -m app.serve
```

On PowerShell, set `$env:PYTHONPATH = "backend"` once, then run the same `uv` commands without their `PYTHONPATH=backend` prefixes. From a separate terminal:

```sh
cd frontend
npm ci
npm run dev
```

The demo uses January 1, 2026 as the reporting reference, with an inclusive start and exclusive end. See the [deployment guide](docs/DEPLOYMENT.md) for hosted PostgreSQL, Vercel and container settings.

## Try a question

| Business question | Result from the seed |
| --- | --- |
| Which product categories declined last quarter? | Electronics had the largest decline, down $100,150.50 in net revenue. |
| Why did revenue decrease in the South region? | South net revenue fell $116,868.05, or 52.06%, versus the preceding quarter. Category, segment, and product contributions reconcile to that change. |
| Which marketing campaigns delivered the highest return on investment? | Lifecycle Studio led observed campaign ROI at 2,281.61%. |
| Identify products with increasing return rates. | Ridge Pack had the largest increase, at 10.66 percentage points. |
| Compare customer retention across acquisition channels. | Organic led the comparison at 52.71% retention. |
| Show monthly revenue trends for the past 12 months. | December 2025 was the highest month at $432,771.95. |
| Which customer segments have the highest average order value? | Enterprise led at $531.75 per completed order. |

The figures describe the synthetic snapshot. [Reference SQL and case questions](evaluations/cases.json) · [Expected rows](evaluations/expected.json)

## Architecture

```mermaid
flowchart LR
    UI["Next.js / TypeScript / Tailwind"] --> API["FastAPI / Pydantic"]
    API --> Queue["Vercel Queues"]
    Queue --> Graph["LangGraph workflow"]
    Graph --> Catalog["YAML semantic catalog"]
    Graph --> Provider["LangChain structured providers"]
    Graph --> Guard["SQLGlot / SQLAlchemy policy"]
    Guard --> Database[("PostgreSQL analytics reader")]
    Graph --> State[("Private session checkpoints")]
    Graph --> Evidence["Verified cells / Plotly / Exports"]
    Evidence --> UI
```

The hosted worker can finish a queued query after the browser closes. PostgreSQL uses separate roles for analytics reads and for writing session checkpoints. [Workflow](docs/AGENT_DESIGN.md) · [Database schema](docs/DATABASE_SCHEMA.md) · [Deployment](docs/DEPLOYMENT.md)

## SQL security

A dedicated database role grants read access to approved columns. SQLGlot checks the full syntax tree and approved sources. The execution service binds values, inspects plans, caps rows and concurrency, and runs reads with database timeouts. Expensive reads may require explicit approval and always pass validation again before execution. [Security architecture and operational assumptions](docs/SECURITY.md)

## Evaluations

The recorded benchmark passed **74 of 74 cases** against the seeded database and controlled fixtures. That includes **52 comparisons with reference SQL results**, **9 SQL policy rejection checks**, and recovery from a PostgreSQL error. Query-bearing cases averaged 3.66 seconds locally, with a P95 of 12.88 seconds including reference queries and checkpointing.

[Measured results](evaluations/results.json) · [Evaluation methodology and commands](docs/EVALUATION.md) · [GitHub Actions workflow](https://github.com/Ramizzx/querypilot-ai/actions)

## Limits

The demo covers one fictional retailer and a fixed set of analysis recipes. Revenue breakdowns describe contributions observed in the seeded data. Browser runs expire after 24 hours by default.

## Contributing and license

[Contribution guide](CONTRIBUTING.md) · [MIT License](LICENSE)
