import asyncio
from datetime import date, datetime
from decimal import Decimal
from math import isfinite
from time import monotonic
from typing import Any, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.guardrails.sql import Scalar, ValidatedQuery


class QueryFailure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class PlanOperation(BaseModel):
    name: str
    depth: int
    estimated_rows: int | None = None
    cost: float | None = None


class Plan(BaseModel):
    cost: float | None = None
    estimated_rows: int | None = None
    operations: list[str] = Field(default_factory=list)
    nodes: list[PlanOperation] = Field(default_factory=list)


class Result(BaseModel):
    id: str
    columns: list[str]
    rows: list[list[Scalar]]
    duration_ms: float
    row_count: int
    truncated: bool
    plan: Plan | None = None


class Adapter(Protocol):
    async def ping(self) -> None: ...
    async def inspect(self, query: ValidatedQuery) -> Plan: ...
    async def execute(self, query: ValidatedQuery, cap: int) -> Result: ...
    async def close(self) -> None: ...


def _safe_error(error: SQLAlchemyError) -> QueryFailure:
    code = getattr(error.orig, "sqlstate", None) if isinstance(error, DBAPIError) else None
    messages = {
        "22012": "Division by zero. Use NULLIF for a zero denominator.",
        "22007": "A date or time value could not be interpreted.",
        "22P02": "A value did not match the expected data type.",
        "42803": "An aggregate or GROUP BY expression is inconsistent.",
        "42883": "A function or operator does not support the supplied argument types.",
        "42P01": "An approved relation was unavailable.",
        "42703": "A column could not be resolved by the database.",
        "42501": "The restricted database account denied access.",
        "57014": "The statement exceeded its time limit or was cancelled.",
    }
    message = messages.get(code or "", "The database could not complete this read. Check SQL and connectivity.")
    return QueryFailure(code if code in messages else "database_error", message)


def _json_value(value: Any) -> Scalar:
    if value is None or isinstance(value, (bool, int, str)):
        return value[:4000] if isinstance(value, str) else value
    if isinstance(value, (Decimal, float)):
        number = float(value)
        return number if isfinite(number) else None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)[:4000]


def _result(cursor: Any, cap: int, started: float) -> Result:
    columns = list(cursor.keys())
    if len(set(columns)) != len(columns):
        raise QueryFailure("ambiguous_output", "Use unique aliases for result columns.")
    returned = cursor.fetchmany(cap + 1)
    return Result(
        id=uuid4().hex,
        columns=columns,
        rows=[[_json_value(value) for value in row] for row in returned[:cap]],
        duration_ms=round((monotonic() - started) * 1000, 1),
        row_count=min(len(returned), cap),
        truncated=len(returned) > cap,
    )


def _operations(node: dict, depth: int = 0) -> list[PlanOperation]:
    return [
        PlanOperation(name=node.get("Node Type", "Unknown"), depth=depth,
                      estimated_rows=node.get("Plan Rows"), cost=node.get("Total Cost")),
        *(operation for child in node.get("Plans", []) for operation in _operations(child, depth + 1)),
    ]


def _bounded(query: ValidatedQuery, count: int) -> str:
    return f"SELECT * FROM ({query.sql}) AS _qp_result LIMIT {count}"


class PostgresAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = create_async_engine(
            settings.database_url.get_secret_value(), pool_pre_ping=True,
            pool_size=settings.database_concurrency, max_overflow=0, pool_timeout=5,
            connect_args={"connect_timeout": 5}, hide_parameters=True,
        )
        self.slots = asyncio.Semaphore(settings.database_concurrency)

    async def _configure(self, conn: Any) -> None:
        await conn.execute(text("SET TRANSACTION READ ONLY"))
        await conn.execute(text("SET LOCAL search_path TO pg_catalog, analytics, pg_temp"))
        await conn.execute(text(f"SET LOCAL statement_timeout = {self.settings.statement_ms}"))
        await conn.execute(text("SET LOCAL lock_timeout = 1000"))

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(text("SELECT order_id FROM analytics.orders LIMIT 1"))

    async def inspect(self, query: ValidatedQuery) -> Plan:
        try:
            async with self.slots, self.engine.begin() as conn:
                await self._configure(conn)
                summary = (await conn.execute(
                    text("EXPLAIN (FORMAT JSON) " + _bounded(query, self.settings.result_rows + 1)),
                    query.params,
                )).scalar_one()[0]["Plan"]
                nodes = _operations(summary)[:80]
                return Plan(cost=summary["Total Cost"], estimated_rows=summary["Plan Rows"],
                            operations=list(dict.fromkeys(operation.name for operation in nodes)), nodes=nodes)
        except SQLAlchemyError as error:
            raise _safe_error(error) from None

    async def execute(self, query: ValidatedQuery, cap: int) -> Result:
        started = monotonic()
        try:
            async with self.slots, self.engine.begin() as conn:
                await self._configure(conn)
                return _result(await conn.execute(text(_bounded(query, cap + 1)), query.params), cap, started)
        except SQLAlchemyError as error:
            raise _safe_error(error) from None

    async def close(self) -> None:
        await self.engine.dispose()


class SnowflakeAdapter:
    """Optional locked-down warehouse with account-managed privileges and cost limits."""

    def __init__(self, settings: Settings):
        self.engine = create_engine(
            settings.database_url.get_secret_value(), pool_pre_ping=True,
            pool_size=settings.database_concurrency, max_overflow=0, pool_timeout=5,
            connect_args={"login_timeout": 5, "network_timeout": 12, "session_parameters": {
                "STATEMENT_TIMEOUT_IN_SECONDS": max(1, settings.statement_ms // 1000),
                "STATEMENT_QUEUED_TIMEOUT_IN_SECONDS": 5,
                "ABORT_DETACHED_QUERY": True,
            }}, hide_parameters=True,
        )
        self.slots = asyncio.Semaphore(settings.database_concurrency)
        self.cap = settings.result_rows

    def _run(self, sql: str, parameters: dict[str, Scalar], cap: int) -> Result:
        started = monotonic()
        try:
            with self.engine.connect() as conn:
                return _result(conn.execute(text(sql), parameters), cap, started)
        except SQLAlchemyError as error:
            raise _safe_error(error) from None

    async def _bounded_run(self, sql: str, parameters: dict[str, Scalar], cap: int) -> Result:
        async def operation() -> Result:
            async with self.slots:
                return await asyncio.to_thread(self._run, sql, parameters, cap)

        running = asyncio.create_task(operation())
        try:
            return await asyncio.shield(running)
        except asyncio.CancelledError:
            running.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
            raise

    async def ping(self) -> None:
        await self._bounded_run("SELECT 1 AS ready", {}, 1)

    async def inspect(self, query: ValidatedQuery) -> Plan:
        result = await self._bounded_run("EXPLAIN USING TABULAR " + _bounded(query, self.cap + 1), query.params, 60)
        columns = [column.lower() for column in result.columns]
        if "operation" in columns:
            index = columns.index("operation")
            return Plan(operations=list(dict.fromkeys(str(row[index]) for row in result.rows if row[index])))
        return Plan()

    async def execute(self, query: ValidatedQuery, cap: int) -> Result:
        return await self._bounded_run(_bounded(query, cap + 1), query.params, cap)

    async def close(self) -> None:
        await asyncio.to_thread(self.engine.dispose)


def create_adapter(settings: Settings) -> Adapter:
    return PostgresAdapter(settings) if settings.dialect == "postgres" else SnowflakeAdapter(settings)
