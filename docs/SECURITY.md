# Security

QueryPilot processes user questions, SQL drafts, and database records as untrusted data. The public demo runs approved recipes over fictional data and disables the direct SQL playground and provider-backed models.

## Query controls

1. PostgreSQL restricts the analytics role to approved columns and views in `analytics`. It cannot read the private checkpoint schema, create objects, or modify analytics data.
2. SQLGlot parses one statement using the configured dialect. An AST allowlist covers query structure, functions, identifiers, casts and nesting. The catalog qualifies columns and resolves physical table references beneath CTEs and subqueries.
3. Named values bind through SQLAlchemy. Text literals are lifted out of SQL syntax, except checked structural interval magnitudes. The policy disallows arbitrary functions, unapproved relations, star projections, write statements, locking clauses, and unbounded query shape.
4. PostgreSQL runs a read-only transaction with local statement and lock timeouts. The application inspects `EXPLAIN (FORMAT JSON)` and applies plan, complexity, concurrency, row, and workflow budgets. Approval can release an eligible read. It cannot release a hard rejection, and execution performs fresh validation.
5. Direct SQL approval tickets are bound to a browser session and the exact submitted SQL and parameters. They expire after three minutes and are consumed once.

## Service controls

- Only administrator-supplied URLs and provider credentials are accepted. Database errors map to known public messages without SQL driver details.
- Hosted live mode requires a server-configured token and priced model entries. An atomic daily reservation in the private state database bounds estimated spend. Each provider call also has prompt, completion, retry, and timeout limits.
- FastAPI bounds JSON bodies, in-flight analyses, SSE connections, and session/peer request rates. Private browser credentials use 256 bits of randomness. Treat them as bearer tokens and use HTTPS beyond loopback.
- Session state, pins, and checkpoints expire after a configured retention window, 24 hours by default. Raw model prompts, SQL, rows, and credentials are excluded from the optional LangSmith stage telemetry.
- Browser output uses escaped text and charts built by the application. CSV exports guard spreadsheet formula prefixes in text values. The API sends reports with attachment and sandbox headers.

## Deployment assumptions

Run this stack against a dedicated database. The bootstrap adjusts public privileges as part of installing the seed. Production uses TLS and separate analytics and state roles. The Vercel deployment coordinates cancellation, run limits, and rate limits in PostgreSQL and uses Vercel's forwarded client address. A container deployment uses one worker and can set additional request and connection limits at its reverse proxy.

The Snowflake adapter needs a dedicated warehouse, a least-privilege role on approved views and tables, statement timeouts, and an account resource monitor. It exposes estimated plan operations, while PostgreSQL also enforces numerical plan cost. Its cloud behavior needs verification against the chosen warehouse.

References. [PostgreSQL privileges](https://www.postgresql.org/docs/17/ddl-priv.html) · [PostgreSQL EXPLAIN](https://www.postgresql.org/docs/17/sql-explain.html) · [SQLGlot](https://sqlglot.com/) · [Snowflake SQLAlchemy](https://docs.snowflake.com/en/developer-guide/python-connector/sqlalchemy)
