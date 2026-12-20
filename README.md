# QueryPilot AI

**From business questions to verified answers.**

QueryPilot AI is an open-source analytics workspace for investigating a fictional global retailer. It plans analytical reads, validates SQL before execution, investigates metric changes, and links the report to query results, semantic definitions, and source tables.

[Launch the public demo](https://querypilot-ai-blond.vercel.app) to explore recorded analyses captured from seeded PostgreSQL. Run the local stack for fresh SQL execution, streaming activity, clarification and approval.

![QueryPilot AI analysis workspace showing the seeded monthly revenue report](screenshots/workspace.png)

[Evaluation dashboard data](evaluations/results.json) · [Architecture](docs/ARCHITECTURE.md) · [Security](docs/SECURITY.md)

![Recorded walkthrough of QueryPilot AI's workspace, query evidence, schema and evaluations](screenshots/demo.gif)

## What it does

- Investigates business questions in Quick Answer, Deep Analysis, and SQL Assistant modes. The workflow can request a clarification, pause for query approval, and attempt up to three repairs.
- Executes approved reads over 66,000 reproducible orders, 120,742 order lines, and 320,843 web sessions. The semantic catalog defines metrics including net revenue, order value, conversion, retention, CAC, and marketing ROI.
- Streams observable LangGraph steps. Reports include Plotly charts, measured results, source SQL, bindings, and evidence at the cell level.
- Provides a SQL playground, a navigable database schema graph, private pinned dashboards, and CSV, SQL, Markdown, PDF, and interactive chart exports.
- Runs predefined analyses without any provider credentials. Administrators can enable OpenAI, Anthropic, or Google models for the structured live workflow.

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

The demo uses January 1, 2026 as the reporting reference, with an inclusive start and exclusive end. See the [environment table and deployment guide](docs/DEPLOYMENT.md) for production settings, hosted live access, and replay deployment.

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
    API --> Graph["LangGraph workflow"]
    Graph --> Catalog["YAML semantic catalog"]
    Graph --> Provider["LangChain structured providers"]
    Graph --> Guard["SQLGlot / SQLAlchemy policy"]
    Guard --> Database[("PostgreSQL analytics reader")]
    Graph --> State[("Private session checkpoints")]
    Graph --> Evidence["Verified cells / Plotly / Exports"]
    Evidence --> UI
```

[LangGraph workflow diagram](docs/AGENT_DESIGN.md) · [Database schema diagram](docs/DATABASE_SCHEMA.md)

The backend uses Python 3.12, FastAPI, SQLAlchemy, psycopg, LangGraph, LangChain, SQLGlot and Plotly. The frontend uses Next.js, TypeScript, Tailwind and CodeMirror. GitHub Actions checks Pytest, static types, Playwright, build output, and seeded integration. Snowflake and LangSmith are optional integrations.

## SQL security

A dedicated database role grants read access to approved columns. SQLGlot checks the full syntax tree and approved sources. The execution service binds values, inspects plans, caps rows and concurrency, and runs reads with database timeouts. Expensive reads may require explicit approval and always pass validation again before execution. [Security architecture and operational assumptions](docs/SECURITY.md)

## Evaluations

The checked-in benchmark contains 74 cases across aggregation, joins, time series, window functions, cohorts, ambiguity, conversation, error recovery, and SQL/request safety. Reference queries are compared by result equivalence. The default run measures predefined analyses and controlled SQL fixtures against PostgreSQL. Paid providers are measured only with an explicit model selection.

The checked-in run passed **74 of 74 cases**, including **52 result-equivalence checks**, **9 SQL policy rejection checks**, and one controlled recovery from a real PostgreSQL error. The local average was 3.66 seconds and the P95 was 12.88 seconds across query-bearing cases, including reference execution and checkpointing.

[Measured results](evaluations/results.json) · [Evaluation methodology and commands](docs/EVALUATION.md) · [GitHub Actions workflow](https://github.com/Ramizzx/querypilot-ai/actions)

## Repository map

| Location | Purpose |
| --- | --- |
| `backend/app` | FastAPI, LangGraph, models, adapters, policy, evidence, exports |
| `backend/tests` | Policy, graph, service and PostgreSQL checks |
| `frontend` | Analysis workspace, SQL editor, schema explorer, dashboards, evaluations and Playwright |
| `datasets` | SQL migration and deterministic generator |
| `evaluations` | Benchmark questions, reference SQL, expected rows, measured runs |
| `scripts` / `screenshots` | Demo capture helpers and actual product views |
| `docs` | Architecture, operating guides, walkthrough and progress |

## Limits and roadmap

The seed covers one retailer. The demo follows supported recipes, and its attribution is observational. Verification is strongest for the defined metrics and the reconciled demo comparisons. Provider quality and Snowflake warehouse behavior need separate live evaluations. The current deployment model uses one API worker for in-flight runs and browser-scoped sessions that expire.

Next development priorities are a durable job queue and shared request limits, authenticated long-lived workspaces, and a broader paid-model benchmark over reviewed business metrics.

## Contributing and license

[Contribution guide](CONTRIBUTING.md) · [MIT License](LICENSE)
