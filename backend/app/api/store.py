from datetime import UTC, datetime
from pathlib import Path
from time import time
from typing import Any

from sqlalchemy import JSON, BigInteger, Column, Float, MetaData, String, Table, and_, delete, select, update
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
