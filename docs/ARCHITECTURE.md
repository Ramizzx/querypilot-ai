# Architecture

QueryPilot AI investigates questions about Meridian Supply, a fictional multichannel retailer. Each report names the approved data sources, SQL, parameters, and result rows behind its findings.

```mermaid
flowchart LR
    UI["Next.js workspace"] -->|"session token and question"| API["FastAPI"]
    API -->|"observable events"| UI
    API --> G["LangGraph StateGraph"]
    G --> C["YAML metric and schema catalog"]
    G -->|"scoped schema and structured prompts"| M["Configured LangChain provider"]
    G --> V["SQLGlot policy and named bindings"]
    V --> E["EXPLAIN and approval"]
    E -->|"read-only role and transaction"| D[("Analytics PostgreSQL")]
    G --> S[("Private Postgres checkpoint and run state")]
    G --> Q["Verification, Plotly, and reports"]
    Q --> API
```

## Application boundaries

- The browser keeps its own random session credential. The API stores only its hash alongside an ownership check for every run, stream, export, SQL approval ticket, and pin.
- LangGraph emits application-defined action events. Clients receive public step labels, duration, status, and succinct outcomes. Checkpoint state and model messages stay on the backend.
- The PostgreSQL analytics role reads explicitly permitted columns. A second role owns the private checkpoint schema and has no analytics privileges. The migration owner is supplied only to the seed command.
- SQL runs with bounded result size, per-statement timeouts, connection pool limits, an attempt budget, and an estimated plan ceiling. Approval applies only after validation.
- Charts come from typed result arrays and an allowlisted renderer. The same evidence objects feed CSV, SQL, Markdown, HTML charts, and PDF exports.

## Deployment profiles

| Profile | Workflow | Data source | State |
| --- | --- | --- | --- |
| Public replay | Interactive selection of recorded analyses | Reports captured from seeded PostgreSQL | Browser-local pins |
| Local seeded | Executes predefined analyses, streams progress, resumes checkpoints | Seeded PostgreSQL | PostgreSQL through Compose, SQLite optional for development |
| Private live | Structured intent, planning, SQL generation and repair with a configured provider | Approved PostgreSQL or Snowflake schema | PostgreSQL in production |

One long-running FastAPI worker owns in-flight cancellation, concurrency, and rate counters. A durable queue and shared rate limiter would be needed before horizontal scaling. Completed and paused sessions are persisted. During restart, the service marks unfinished executions as failed.

Key API and architecture references. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) · [FastAPI streaming responses](https://fastapi.tiangolo.com/advanced/custom-response/) · [SQLAlchemy PostgreSQL transactions](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)
