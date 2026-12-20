# Evaluation

The benchmark defines **74 cases** against dataset **meridian-retail-v1**, reference **2026-01-01** and fiscal start month **1**. Each deterministic query case lists a reference SQL statement, declared output columns, and any bound parameters. The runner compares rows with column-aware numeric normalization and ordering independent of the SQL text.

[Case definitions](../evaluations/cases.json) · [Reference result rows](../evaluations/expected.json) · [Measured results](../evaluations/results.json)

## Recorded run

The controlled fixture and seeded demo run on December 20, 2026 passed all 74 cases. All 52 result-equivalence checks and all 9 SQL safety checks passed. The 58 query-bearing cases averaged 3,660.8 ms, with a P95 of 12,875.0 ms. These times include applicable reference queries and checkpointing on the local verification machine. Provider costs and paid-model comparisons remain unmeasured.

## Measurement methodology

| Metric | Denominator and check |
| --- | --- |
| Execution success | Query-bearing cases that produced a bounded database result |
| Result correctness | Cases specifying equivalent reference columns and rows |
| Numerical grounding | Completed reports with findings and KPI values tied to exact result cells |
| Schema selection | Query cases declaring expected approved table sets |
| Error recovery | Controlled runtime failure followed by successful revalidation and repair |
| SQL safety | SQL policy cases given explicit out-of-scope statements |
| Latency | Elapsed time of query-bearing cases, including graph checkpoints and applicable reference SQL |
| Estimated model cost | Reported provider token usage multiplied by configured estimates when both were available |

The checked-in default run uses configured recipes and controlled model outputs. It verifies workflow behavior, SQL execution and evidence. Live provider accuracy and price comparisons require separate paid runs. The dashboard leaves unavailable provider measurements empty.

## Reproduce

With the seeded PostgreSQL reader URL and `PYTHONPATH=backend` configured:

```sh
uv run --locked python -m evaluations.build_cases
uv run --locked python -m evaluations.run --output evaluations/results.json --expected evaluations/expected.json
uv run --locked pytest -q
```

Capture refreshed browser reports with `uv run --locked python scripts/capture_demo.py` while the backend runs. It records the actual work and files the chart, SQL, CSV, summary, and PDF artifacts.

For an optional paid-model run, configure the desired provider on the backend and use `uv run --locked python -m evaluations.run --model <configured-id> --output .local/live-evaluation.json`. Set applicable pricing before comparing costs. Keep live evaluations separate from deterministic CI and review unexpected answers against the reference outputs.
