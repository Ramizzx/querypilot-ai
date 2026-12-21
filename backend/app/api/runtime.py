import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from datetime import UTC, datetime
from time import monotonic, time
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from langsmith import tracing_context
from sqlalchemy.exc import SQLAlchemyError

from app.agents.providers import Model, ModelFailure, ProviderModel
from app.api.models import AnalysisInput, AnalysisView, Event, ResumeInput
from app.api.queue import AnalysisJob, publish
from app.api.store import Store, expire_job
from app.config import Settings
from app.database.adapter import Adapter, create_adapter
from app.graph.workflow import Workflow
from app.tools.query import QueryTools

LOGGER = logging.getLogger("querypilot")
ACTIVE_LIMIT = 170


class Runtime:
    def __init__(
        self, settings: Settings, store: Store, database: Adapter, checkpointer: BaseCheckpointSaver,
        model_factory: Callable[[str], Model] | None = None,
    ):
        self.settings = settings
        self.store = store
        self.database = database
        self.queries = QueryTools(settings, database)
        self.checkpointer = checkpointer
        self.models: dict[str, Model] = {}
        self.workflow = Workflow(settings, self.queries, model_factory or self.model)
        self.graph = self.workflow.compile(checkpointer)
        self.tasks: dict[str, tuple[str, asyncio.Task[None]]] = {}
        self.lock = asyncio.Lock()
        self.reaper: asyncio.Task | None = None

    def model(self, key: str) -> Model:
        available = self.settings.available_models()
        if key not in available:
            raise ModelFailure("This model is currently unavailable.")
        if key not in self.models:
            self.models[key] = ProviderModel(available[key], self.store.reserve)
        return self.models[key]

    def _capacity(self, owner: str) -> None:
        if len(self.tasks) >= self.settings.max_active_runs:
            raise HTTPException(429, "The analysis service is at capacity.")
        if any(active_owner == owner for active_owner, _ in self.tasks.values()):
            raise HTTPException(409, "An analysis is already running in this browser session.")

    async def record(self, run: str, owner: str) -> dict:
        record = await self.store.get(run, owner, "run")
        if record is None:
            raise HTTPException(404, "Analysis not found.")
        return expire_job(record)

    async def start(self, owner: str, request: AnalysisInput) -> AnalysisView:
        async with self.lock:
            if not self.settings.queue_enabled:
                self._capacity(owner)
            previous = None
            if request.previous_id:
                ancestor = await self.record(request.previous_id, owner)
                if ancestor["status"] != "completed":
                    raise HTTPException(409, "Follow-ups require a completed analysis.")
                previous = ancestor.get("intent")
            run = uuid4().hex
            view = AnalysisView(id=run, question=request.question, source=request.source,
                                mode=request.mode, created_at=datetime.now(UTC).isoformat(), status="running")
            record = view.model_dump(mode="json")
            record["model"] = request.model
            payload = {"request": request.model_dump(mode="json"), "previous": previous}
            if self.settings.queue_enabled:
                await self._enqueue(run, owner, record, {"input": payload})
            else:
                await self.store.create(run, owner, "run", record, status="running")
                self._start_task(run, owner, record, payload)
        return view

    async def resume(self, run: str, owner: str, answer: ResumeInput) -> AnalysisView:
        async with self.lock:
            if not self.settings.queue_enabled:
                self._capacity(owner)
            previous = await self.record(run, owner)
            if previous["status"] == "clarification" and answer.clarification is not None:
                value: str | bool = answer.clarification
            elif previous["status"] == "approval" and answer.approve is not None:
                value = answer.approve
            else:
                raise HTTPException(409, "This analysis is not waiting for that response.")
            record = {**previous, "status": "running", "pending": None}
            if self.settings.queue_enabled:
                await self._enqueue(run, owner, record, {"resume": value}, previous)
            else:
                await self.store.write(run, owner, "run", record, "running")
                self._start_task(run, owner, record, Command(resume=value))
        return AnalysisView.model_validate(record)

    async def _enqueue(
        self, run: str, owner: str, record: dict, payload: dict, previous: dict | None = None,
    ) -> None:
        job = AnalysisJob(run=run, id=uuid4().hex)
        retention = self.settings.analysis_timeout + 75
        queued = {**record, "job": payload, "job_id": job.id, "job_expires": time() + retention}
        await self.store.schedule(run, owner, queued, self.settings.max_active_runs, previous)
        try:
            async with asyncio.timeout(12):
                await publish(job, retention)
        except Exception as error:
            LOGGER.error("Could not enqueue analysis %s (%s).", run, type(error).__name__)
            fallback = previous or {**record, "status": "failed", "error": "Analysis delivery failed. Try again."}
            await self.store.replace_run(run, owner, queued, fallback)
            raise HTTPException(503, "The analysis could not be queued. Try again.") from None

    async def process(self, job: AnalysisJob) -> None:
        async with self.store.claim(job.run, job.id) as delivery:
            if delivery is None:
                return
            owner, record = delivery
            payload = record["job"]
            event = Command(resume=payload["resume"]) if "resume" in payload else payload["input"]
            await self._drive(job.run, owner, record, event, job_id=job.id)
        await self.prune()

    def _start_task(self, run: str, owner: str, record: dict, event: dict | Command) -> None:
        task = asyncio.create_task(self._drive(run, owner, record, event))
        self.tasks[run] = (owner, task)
        task.add_done_callback(lambda done: self._finished(run, done))

    def _finished(self, run: str, task: asyncio.Task[None]) -> None:
        self.tasks.pop(run, None)
        if not task.cancelled() and task.exception() is not None:
            LOGGER.error("Could not persist the outcome of analysis %s.", run)

    async def _persist(self, run: str, owner: str, record: dict, job_id: str | None) -> bool:
        if job_id is not None:
            return await self.store.replace_run(run, owner, {"status": "running", "job_id": job_id}, record)
        await self.store.write(run, owner, "run", record, record["status"])
        return True

    async def _drive(
        self, run: str, owner: str, record: dict, event: dict | Command | None, *, job_id: str | None = None,
    ) -> None:
        started = monotonic()
        accumulated = record["duration_ms"] or 0
        config: RunnableConfig = {"configurable": {"thread_id": f"{owner}:{run}"}, "recursion_limit": 85}
        try:
            async with asyncio.timeout(self.settings.analysis_timeout):
                with tracing_context(enabled=False):
                    snapshot = await self.graph.aget_state(config) if job_id is not None else None
                    if snapshot and snapshot.created_at:
                        if (isinstance(event, Command) and snapshot.interrupts
                                and snapshot.interrupts[0].id == record.get("interrupt_id")):
                            snapshot = None
                        elif snapshot.next and not snapshot.interrupts:
                            # A previous delivery checkpointed the graph before losing its worker.
                            snapshot, event = None, None
                    else:
                        snapshot = None
                    if snapshot is None:
                        async for item in self.graph.astream(event, config, stream_mode="custom"):
                            if len(record["events"]) < ACTIVE_LIMIT:
                                record["events"].append(Event.model_validate(item).model_dump(mode="json"))
                                if not await self._persist(run, owner, record, job_id):
                                    return
                        snapshot = await self.graph.aget_state(config)
            if snapshot.interrupts:
                pending = snapshot.interrupts[0].value
                record.update(status=pending["kind"], pending=pending, interrupt_id=snapshot.interrupts[0].id)
            elif snapshot.values.get("error"):
                record.update(status="failed", error=snapshot.values["error"])
            elif snapshot.values.get("answer"):
                record.update(status="completed", report=snapshot.values["answer"], intent=snapshot.values.get("intent"))
            else:
                record.update(status="failed", error="The workflow ended without verified evidence.")
        except TimeoutError:
            record.update(status="failed", error="The analysis exceeded its time budget.")
        except ModelFailure as error:
            record.update(status="failed", error=str(error))
        except asyncio.CancelledError:
            if job_id is not None:
                raise
            record.update(status="cancelled", error="Analysis cancelled.")
        except Exception as error:
            if job_id is not None and isinstance(error, SQLAlchemyError):
                raise
            LOGGER.error("Analysis %s stopped in %s.", run, type(error).__name__)
            record.update(status="failed", error="The analysis could not be completed.")
        record["duration_ms"] = round(accumulated + (monotonic() - started) * 1000, 1)
        record.pop("job", None)
        record.pop("job_expires", None)
        await self._persist(run, owner, record, job_id)

    async def cancel(self, run: str, owner: str) -> AnalysisView:
        async with self.lock:
            record = await self.record(run, owner)
            matching = self.tasks.get(run)
            if matching and matching[0] == owner:
                matching[1].cancel()
                with suppress(asyncio.CancelledError):
                    await matching[1]
                record = await self.record(run, owner)
            if record["status"] in {"running", "clarification", "approval"}:
                cancelled = {**record, "status": "cancelled", "pending": None, "error": "Analysis cancelled."}
                cancelled.pop("job", None)
                cancelled.pop("job_expires", None)
                if self.settings.queue_enabled:
                    record = cancelled if await self.store.replace_run(run, owner, record, cancelled) \
                        else await self.record(run, owner)
                else:
                    await self.store.write(run, owner, "run", cancelled, "cancelled")
                    record = cancelled
            return AnalysisView.model_validate(record)

    async def prune(self) -> None:
        try:
            removed = []
            for run, owner in await self.store.expired_threads():
                await self.checkpointer.adelete_thread(f"{owner}:{run}")
                removed.append(run)
            await self.store.delete_expired(removed)
        except Exception:
            LOGGER.info("Session expiry will be retried.")

    async def reap(self) -> None:
        while True:
            await self.prune()
            await asyncio.sleep(900)

    async def close(self) -> None:
        if self.reaper:
            self.reaper.cancel()
            with suppress(asyncio.CancelledError):
                await self.reaper
        tasks = [task for _, task in self.tasks.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.workflow.telemetry:
            await asyncio.gather(*list(self.workflow.telemetry), return_exceptions=True)


@asynccontextmanager
async def runtime_context(
    settings: Settings, database: Adapter | None = None, model_factory: Callable[[str], Model] | None = None,
) -> AsyncIterator[Runtime]:
    store = Store(settings)
    database = database or create_adapter(settings)
    async with AsyncExitStack() as stack:
        stack.push_async_callback(store.close)
        stack.push_async_callback(database.close)
        saver: AsyncPostgresSaver | AsyncSqliteSaver
        async with store.setup_lock():
            await store.setup()
            if store.url.drivername == "postgresql+psycopg":
                url = store.url.set(drivername="postgresql").render_as_string(hide_password=False)
                saver = await stack.enter_async_context(AsyncPostgresSaver.from_conn_string(url))
            else:
                path = store.url.database or ":memory:"
                graph_file = path + ".graph.db" if path != ":memory:" else path
                saver = await stack.enter_async_context(AsyncSqliteSaver.from_conn_string(graph_file))
            await saver.setup()
        runtime = Runtime(settings, store, database, saver, model_factory)
        if not settings.queue_enabled:
            await store.interrupted_by_restart()
            runtime.reaper = asyncio.create_task(runtime.reap())
        stack.push_async_callback(runtime.close)
        yield runtime
