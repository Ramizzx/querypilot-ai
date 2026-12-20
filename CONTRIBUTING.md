# Contributing

Use Python 3.12, Node.js 24, and the checked-in lockfiles. Keep changes scoped and explain data-grain or SQL security changes in the pull request.

1. Reproduce the change on the seeded database.
2. Run `uv run --locked ruff check backend datasets evaluations scripts` and `uv run --locked mypy backend/app datasets`.
3. Run `uv run --locked pytest`. Set `QP_TEST_DATABASE_URL` to a dedicated seeded reader for integration tests.
4. Run `npm ci`, `npm run lint`, `npm run typecheck`, and `npm run build` from `frontend`.
5. Run Playwright against the local stack for workflow or UI changes.
6. If a metric or dataset changes, update its catalog entry, benchmark oracle, and expected-output artifact. Explain the version change.

Keep model credentials and database passwords outside commits. Use fictional examples in reports, tests, screenshots and recordings. Report security concerns through the repository's private vulnerability reporting channel when available.
