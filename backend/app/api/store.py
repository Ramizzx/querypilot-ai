from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import time
from typing import Any

import psycopg
from fastapi import HTTPException
from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    and_,
    delete,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings

_METADATA = MetaData()
_RECORDS = Table(
    "qp_records", _METADATA,
    Column("id", String(32), primary_key=True),
    Column("owner", String(64), nullable=False, index=True),
    Column("kind", String(16), nullable=False),
    Column("status", String(16), nullable=False),
    Column("created", Float, nullable=False),
    Column("expires", Float, nullable=False, index=True),
    Column("payload", JSON, nullable=False),
)
_SPEND = Table(
    "qp_model_budget", _METADATA,
    Column("day", String(10), primary_key=True),
    Column("reserved_microdollars", BigInteger, nullable=False),
)
_RATE = Table(
    "qp_request_windows", _METADATA,
    Column("key", String(80), primary_key=True),
    Column("minute", Integer, primary_key=True, index=True),
    Column("hits", Integer, nullable=False),
)


def _generation(record: dict) -> Any:
    return _RECORDS.c.payload["job_id"].as_string() == record.get("job_id")


def expire_job(record: dict) -> dict:
    if record["status"] == "running" and record.get("job_expires", float("inf")) <= time():
        return {**record, "status": "failed", "error": "The analysis did not finish in time. Try again."}
    return record


class Store:
    def __init__(self, settings: Settings):
        self.url = make_url(settings.state_url.get_secret_value())
        if self.url.drivername not in {"postgresql+psycopg", "sqlite+aiosqlite"}:
            raise ValueError("Use PostgreSQL or SQLite for application state.")
        if self.url.drivername == "sqlite+aiosqlite" and self.url.database and self.url.database != ":memory:":
            Path(self.url.database).parent.mkdir(parents=True, exist_ok=True)
        pool = {"connect_args": {"connect_timeout": 6}, "pool_timeout": 5} if self.url.drivername == "postgresql+psycopg" else {}
        self.engine = create_async_engine(self.url, hide_parameters=True, pool_pre_ping=True, **pool)
        self.retention_seconds = settings.retention_hours * 3600
        self.daily_ceiling = int(settings.daily_cost_limit_usd * 1_000_000)

    async def setup(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(_METADATA.create_all)

    @asynccontextmanager
    async def setup_lock(self) -> AsyncIterator[None]:
        if self.url.drivername != "postgresql+psycopg":
            yield
            return
        # Checkpoint setup creates indexes concurrently, so the lock holder must remain outside a transaction.
        url = self.url.set(drivername="postgresql").render_as_string(hide_password=False)
        async with await psycopg.AsyncConnection.connect(url, autocommit=True, connect_timeout=6) as connection:
            await connection.execute("SELECT pg_advisory_lock(76134017)")
            yield

    def _record_scope(self, key: str, owner: str, kind: str) -> Any:
        return and_(_RECORDS.c.id == key, _RECORDS.c.owner == owner, _RECORDS.c.kind == kind,
                    _RECORDS.c.expires > time())

    async def create(
        self, key: str, owner: str, kind: str, payload: dict, status: str = "", ttl: int | None = None,
    ) -> None:
        now = time()
        async with self.engine.begin() as connection:
            await connection.execute(_RECORDS.insert().values(
                id=key, owner=owner, kind=kind, status=status, payload=payload,
                created=now, expires=now + (ttl or self.retention_seconds),
            ))

    async def get(self, key: str, owner: str, kind: str) -> dict | None:
        async with self.engine.connect() as connection:
            return (await connection.execute(
                select(_RECORDS.c.payload).where(self._record_scope(key, owner, kind))
            )).scalar_one_or_none()

    async def write(self, key: str, owner: str, kind: str, payload: dict, status: str) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(update(_RECORDS).where(
                self._record_scope(key, owner, kind)
            ).values(payload=payload, status=status))

    async def schedule(self, run: str, owner: str, payload: dict, maximum: int, previous: dict | None) -> None:
        now = time()
        async with self.engine.begin() as connection:
            await connection.execute(select(func.pg_advisory_xact_lock(76134018)))
            active, owned = (await connection.execute(select(
                func.count(), func.count().filter(_RECORDS.c.owner == owner),
            ).where(
                _RECORDS.c.kind == "run", _RECORDS.c.status == "running", _RECORDS.c.expires > now,
                _RECORDS.c.payload["job_expires"].as_float() > now,
            ))).one()
            if owned:
                raise HTTPException(409, "An analysis is already running in this browser session.")
            if active >= maximum:
                raise HTTPException(429, "The analysis service is at capacity.")
            if previous is None:
                await connection.execute(_RECORDS.insert().values(
                    id=run, owner=owner, kind="run", status="running", payload=payload,
                    created=now, expires=now + self.retention_seconds,
                ))
            else:
                result = await connection.execute(update(_RECORDS).where(
                    self._record_scope(run, owner, "run"), _RECORDS.c.status == previous["status"],
                    _generation(previous),
                ).values(payload=payload, status="running"))
                if not result.rowcount:
                    raise HTTPException(409, "This analysis has changed. Reload it and try again.")

    @asynccontextmanager
    async def claim(self, run: str, job_id: str) -> AsyncIterator[tuple[str, dict] | None]:
        async with self.engine.begin() as connection:
            # The first half of the run UUID fits a signed PostgreSQL advisory key after shifting the range.
            lock_key = int(run[:16], 16) - 2**63
            locked = await connection.scalar(select(func.pg_try_advisory_xact_lock(lock_key)))
            if not locked:
                raise RuntimeError("Analysis delivery is already in progress.")
            match = (await connection.execute(select(_RECORDS.c.owner, _RECORDS.c.payload).where(
                _RECORDS.c.id == run, _RECORDS.c.kind == "run", _RECORDS.c.status == "running",
                _RECORDS.c.expires > time(), _RECORDS.c.payload["job_expires"].as_float() > time(),
                _RECORDS.c.payload["job_id"].as_string() == job_id,
            ))).one_or_none()
            yield (match.owner, match.payload) if match else None

    async def replace_run(self, run: str, owner: str, expected: dict, payload: dict) -> bool:
        async with self.engine.begin() as connection:
            result = await connection.execute(update(_RECORDS).where(
                self._record_scope(run, owner, "run"), _RECORDS.c.status == expected["status"],
                _generation(expected),
            ).values(payload=payload, status=payload["status"]))
            return bool(result.rowcount)

    async def allow_request(self, key: str, maximum: int) -> bool:
        statement = pg_insert(_RATE).values(key=key, minute=int(time()) // 60, hits=1)
        async with self.engine.begin() as connection:
            return (await connection.execute(statement.on_conflict_do_update(
                index_elements=[_RATE.c.key, _RATE.c.minute],
                set_={"hits": _RATE.c.hits + 1}, where=_RATE.c.hits < maximum,
            ).returning(_RATE.c.hits))).scalar_one_or_none() is not None

    async def take(self, key: str, owner: str, kind: str) -> dict | None:
        async with self.engine.begin() as connection:
            return (await connection.execute(delete(_RECORDS).where(
                self._record_scope(key, owner, kind)
            ).returning(_RECORDS.c.payload))).scalar_one_or_none()

    async def recent(self, owner: str, kind: str, limit: int = 35) -> list[dict]:
        async with self.engine.connect() as connection:
            return list((await connection.execute(
                select(_RECORDS.c.payload).where(
                    _RECORDS.c.owner == owner, _RECORDS.c.kind == kind, _RECORDS.c.expires > time(),
                ).order_by(_RECORDS.c.created.desc()).limit(limit)
            )).scalars())

    async def interrupted_by_restart(self) -> None:
        async with self.engine.begin() as connection:
            records = (await connection.execute(select(_RECORDS.c.id, _RECORDS.c.payload).where(
                _RECORDS.c.kind == "run", _RECORDS.c.status == "running",
            ))).all()
            for key, payload in records:
                payload["status"] = "failed"
                payload["error"] = "The analysis service restarted during this run."
                await connection.execute(update(_RECORDS).where(_RECORDS.c.id == key).values(
                    status="failed", payload=payload,
                ))

    async def expired_threads(self) -> list[tuple[str, str]]:
        async with self.engine.connect() as connection:
            return [(row.id, row.owner) for row in (await connection.execute(
                select(_RECORDS.c.id, _RECORDS.c.owner).where(
                    _RECORDS.c.expires <= time(), _RECORDS.c.kind == "run",
                ).limit(200)
            )).all()]

    async def delete_expired(self, deleted_threads: list[str]) -> None:
        async with self.engine.begin() as connection:
            await connection.execute(delete(_RECORDS).where(
                _RECORDS.c.expires <= time(),
                (_RECORDS.c.kind != "run") | _RECORDS.c.id.in_(deleted_threads),
            ))
            await connection.execute(delete(_RATE).where(_RATE.c.minute < int(time()) // 60 - 1))

    async def reserve(self, amount: int) -> bool:
        if amount > self.daily_ceiling:
            return False
        day = datetime.now(UTC).date().isoformat()
        insert = pg_insert if self.url.drivername == "postgresql+psycopg" else sqlite_insert
        statement = insert(_SPEND).values(day=day, reserved_microdollars=amount)
        async with self.engine.begin() as connection:
            return (await connection.execute(statement.on_conflict_do_update(
                index_elements=[_SPEND.c.day],
                set_={"reserved_microdollars": _SPEND.c.reserved_microdollars + amount},
                where=_SPEND.c.reserved_microdollars + amount <= self.daily_ceiling,
            ).returning(_SPEND.c.day))).scalar_one_or_none() is not None

    async def close(self) -> None:
        await self.engine.dispose()
