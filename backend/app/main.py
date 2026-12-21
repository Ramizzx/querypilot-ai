import asyncio
import hashlib
import hmac
import json
import os
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlglot import parse_one

from app.agents.providers import Model
from app.agents.recipes import EXAMPLES, FILTER_QUESTIONS
from app.api.exports import csv_export, interactive_chart, markdown_export, pdf_export, sql_export
from app.api.middleware import RateLimit, RequestBoundary
from app.api.models import (
    AnalysisInput,
    AnalysisView,
    Health,
    Identifier,
    Pin,
    PinInput,
    ResumeInput,
    SqlExecution,
    SqlInput,
    SqlOutput,
    Validation,
)
from app.api.runtime import Runtime, runtime_context
from app.api.store import expire_job
from app.config import Settings, get_settings
from app.database.adapter import Adapter, Plan, QueryFailure
from app.guardrails.sql import NamedPostgresGenerator, PolicyError, ValidatedQuery
from app.semantic_layer.catalog import CATALOG, Metric

SESSION_HEADER = re.compile(r"^[A-Za-z0-9_-]{43}$")
EVALUATION_PATH = Path(__file__).resolve().parents[2] / "evaluations" / "results.json"


@lru_cache(maxsize=4)
def evaluation_snapshot(mtime: float) -> dict:
    return json.loads(EVALUATION_PATH.read_text(encoding="utf-8"))


def _owner(session_token: Annotated[str | None, Header(alias="X-QueryPilot-Session")] = None) -> str:
    if not session_token or not SESSION_HEADER.fullmatch(session_token):
        raise HTTPException(401, "A browser session credential is required.")
    return hashlib.sha256(session_token.encode()).hexdigest()


Owner = Annotated[str, Depends(_owner)]


def _runtime(request: Request) -> Runtime:
    return request.app.state.runtime


Active = Annotated[Runtime, Depends(_runtime)]


def _live_guard(runtime: Runtime, token: str | None = None, model: str | None = None) -> None:
    settings = runtime.settings
    if not settings.live_enabled:
        raise HTTPException(403, "Live model access is disabled.")
    if settings.live_access_token and not hmac.compare_digest(
        (token or "").encode(), settings.live_access_token.get_secret_value().encode(),
    ):
        raise HTTPException(403, "Live model access requires an access token.")
    if model is not None and model not in settings.available_models():
        raise HTTPException(422, "Select an available model.")


def _sql_signature(request: SqlInput) -> str:
    payload = json.dumps([request.sql, request.params], ensure_ascii=True, sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def _plan_response(query: ValidatedQuery, plan: Plan | None, requires: bool, dialect: str) -> Validation:
    parsed = parse_one(query.sql, read=dialect)
    formatted = NamedPostgresGenerator(dialect="postgres", pretty=True).generate(parsed) if dialect == "postgres" \
        else parsed.sql(dialect=dialect, pretty=True)
    details = "This statement selects " + ", ".join(query.tables) + "."
    if plan and plan.operations:
        details += " Estimated operations: " + ", ".join(plan.operations[:12]) + "."
        if "Seq Scan" in plan.operations:
            details += " Consider narrowing the date range or preaggregating before a one-to-many join."
    return Validation(
        accepted=True, message="Read-only policy passed.", sql=query.sql, formatted=formatted,
        params=query.params, tables=list(query.tables), plan=plan, requires_approval=requires,
        explanation=details,
    )


def create_app(
    settings: Settings | None = None, adapter: Adapter | None = None,
    model_factory: Callable[[str], Model] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    limiter = RateLimit()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with runtime_context(settings, adapter, model_factory) as runtime:
            app.state.runtime = runtime
            yield

    application = FastAPI(
        title="QueryPilot AI", version="0.1.0", docs_url="/docs", redoc_url=None, lifespan=lifespan,
        description="Session-scoped analytics, evidence and controlled read-only SQL.",
    )
    application.add_middleware(RequestBoundary)
    application.add_middleware(
        CORSMiddleware, allow_origins=settings.browser_origins, allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-QueryPilot-Session", "X-QueryPilot-Live", "Last-Event-ID"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
    stream_slots = asyncio.Semaphore(settings.max_active_runs * 3)

    @application.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = [".".join(str(part) for part in issue["loc"]) for issue in error.errors()[:5]]
        return JSONResponse({"detail": "Invalid request fields: " + ", ".join(fields)}, status_code=422)

    async def meter(request: Request, runtime: Runtime, owner: str) -> None:
        peer = request.client.host if request.client else "unknown"
        if settings.queue_enabled and os.getenv("VERCEL") == "1":
            try:
                peer = str(ip_address(request.headers.get("x-vercel-forwarded-for", "")))
            except ValueError:
                pass
        for prefix, identity, maximum in (
            ("peer:", peer, settings.rate_per_minute * 4), ("session:", owner, settings.rate_per_minute),
        ):
            if settings.queue_enabled:
                key = prefix + hashlib.sha256(identity.encode()).hexdigest()
                allowed = await runtime.store.allow_request(key, maximum)
            else:
                allowed = limiter.allow(prefix + identity, maximum)
            if not allowed:
                raise HTTPException(429, "Request rate exceeded. Try again shortly.", headers={"Retry-After": "60"})

    @application.get("/api/health", response_model=Health)
    async def health(runtime: Active, response: Response) -> Health:
        ready = True
        try:
            async with asyncio.timeout(4):
                await runtime.database.ping()
        except Exception:
            ready = False
            response.status_code = 503
        return Health(status="ready" if ready else "degraded", dataset=CATALOG.dataset,
                      reference_date=settings.report_date, fiscal_start_month=settings.fiscal_start_month,
                      dialect=settings.dialect, demo_available=settings.dialect == "postgres",
                      sql_enabled=settings.enable_sql, live_requires_token=bool(settings.live_access_token),
                      models=[{"id": model.id, "provider": model.provider, "model": model.model}
                              for model in settings.available_models().values()])

    @application.get("/api/demo/examples")
    async def examples() -> list[dict[str, str]]:
        return [{"id": key, "question": question} for key, question in EXAMPLES]

    @application.get("/api/schema")
    async def schema() -> dict:
        return CATALOG.subset(list(CATALOG.tables), [])

    @application.get("/api/metrics")
    async def metrics() -> dict[str, Metric]:
        return CATALOG.metrics

    @application.get("/api/evaluations")
    async def evaluations() -> dict:
        return evaluation_snapshot(EVALUATION_PATH.stat().st_mtime) if EVALUATION_PATH.exists() else {
            "status": "unavailable",
            "message": "No measured benchmark artifact has been produced.",
        }

    @application.post("/api/analysis", response_model=AnalysisView, status_code=202)
    async def start(
        body: AnalysisInput, request: Request, runtime: Active, owner: Owner,
        live_token: Annotated[str | None, Header(alias="X-QueryPilot-Live")] = None,
    ) -> AnalysisView:
        await meter(request, runtime, owner)
        if body.source == "live":
            _live_guard(runtime, live_token, body.model or "")
        if body.source == "demo" and settings.dialect != "postgres":
            raise HTTPException(422, "The predefined analytics demo uses PostgreSQL.")
        return await runtime.start(owner, body)

    @application.get("/api/analysis", response_model=list[AnalysisView])
    async def history(runtime: Active, owner: Owner) -> list[AnalysisView]:
        return [AnalysisView.model_validate({**expire_job(record), "events": [], "report": None})
                for record in await runtime.store.recent(owner, "run")]

    @application.get("/api/analysis/{run}", response_model=AnalysisView)
    async def analysis(run: Identifier, runtime: Active, owner: Owner) -> AnalysisView:
        return AnalysisView.model_validate(await runtime.record(run, owner))

    @application.post("/api/analysis/{run}/resume", response_model=AnalysisView, status_code=202)
    async def resume(
        run: Identifier, body: ResumeInput, request: Request, runtime: Active, owner: Owner,
        live_token: Annotated[str | None, Header(alias="X-QueryPilot-Live")] = None,
    ) -> AnalysisView:
        await meter(request, runtime, owner)
        record = await runtime.record(run, owner)
        if record["source"] == "live":
            _live_guard(runtime, live_token, record.get("model", ""))
        return await runtime.resume(run, owner, body)

    @application.delete("/api/analysis/{run}", response_model=AnalysisView)
    async def cancel(run: Identifier, request: Request, runtime: Active, owner: Owner) -> AnalysisView:
        await meter(request, runtime, owner)
        return await runtime.cancel(run, owner)

    @application.get("/api/analysis/{run}/events",
                     responses={200: {"content": {"text/event-stream": {}}}}, response_class=StreamingResponse)
    async def events(
        run: Identifier, request: Request, runtime: Active, owner: Owner,
        last_event_id: Annotated[int, Header(alias="Last-Event-ID", ge=0, le=170)] = 0,
    ) -> StreamingResponse:
        await runtime.record(run, owner)
        if stream_slots.locked():
            raise HTTPException(429, "The event stream is at capacity.")
        await stream_slots.acquire()

        async def stream() -> AsyncIterator[str]:
            index = last_event_id
            heartbeat = 0
            try:
                while not await request.is_disconnected():
                    record = await runtime.record(run, owner)
                    for item in record["events"][index:]:
                        index += 1
                        yield f"id: {index}\nevent: step\ndata: {json.dumps(item)}\n\n"
                    if record["status"] != "running":
                        yield "event: state\ndata: " + json.dumps({"status": record["status"]}) + "\n\n"
                        return
                    if heartbeat % 30 == 0:
                        yield ": heartbeat\n\n"
                    heartbeat += 1
                    await asyncio.sleep(.3)
            finally:
                stream_slots.release()

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    def allow_sql() -> None:
        if not settings.enable_sql:
            raise HTTPException(403, "The SQL playground is available in local or private deployments.")

    @application.post("/api/sql/validate", response_model=Validation)
    async def validate_sql(body: SqlInput, request: Request, runtime: Active, owner: Owner) -> Validation:
        allow_sql()
        await meter(request, runtime, owner)
        try:
            query, plan, requires = await runtime.queries.validate(body.sql, body.params)
        except (PolicyError, QueryFailure) as error:
            return Validation(accepted=False, message=str(error))
        response = _plan_response(query, plan, requires, settings.dialect)
        if requires:
            ticket = uuid4().hex
            await runtime.store.create(ticket, owner, "approval", {"signature": _sql_signature(body)}, ttl=180)
            response.approval_id = ticket
        return response

    @application.post("/api/sql/execute", response_model=SqlOutput)
    async def execute_sql(body: SqlExecution, request: Request, runtime: Active, owner: Owner) -> SqlOutput:
        allow_sql()
        await meter(request, runtime, owner)
        approved = False
        if body.approval_id:
            record = await runtime.store.take(body.approval_id, owner, "approval")
            if not record or not hmac.compare_digest(record["signature"], _sql_signature(body)):
                raise HTTPException(409, "The approval is expired or belongs to a different query.")
            approved = True
        try:
            query, result = await runtime.queries.execute(body.sql, body.params, approved)
        except PolicyError as error:
            raise HTTPException(400, str(error)) from None
        except QueryFailure as error:
            status = 409 if error.code == "approval_required" else 422
            raise HTTPException(status, str(error)) from None
        result_output = SqlOutput(validation=_plan_response(query, result.plan, False, settings.dialect), result=result)
        await runtime.store.create(result.id, owner, "sql", {"id": result.id, "sql": body.sql, "params": body.params,
                                   "row_count": result.row_count, "duration_ms": result.duration_ms})
        return result_output

    @application.get("/api/sql/history")
    async def sql_history(runtime: Active, owner: Owner) -> list[dict]:
        allow_sql()
        return await runtime.store.recent(owner, "sql")

    @application.post("/api/dashboard", response_model=Pin, status_code=201)
    async def pin(body: PinInput, request: Request, runtime: Active, owner: Owner) -> Pin:
        await meter(request, runtime, owner)
        record = await runtime.record(body.analysis_id, owner)
        view = AnalysisView.model_validate(record)
        if not view.report:
            raise HTTPException(404, "No report is available for this analysis.")
        evidence = next((item for item in view.report.evidence if item.result and item.result.id == body.query_id), None)
        if evidence is None:
            raise HTTPException(404, "Evidence not found.")
        existing = await runtime.store.recent(owner, "pin", 20)
        if len(existing) >= 20:
            raise HTTPException(409, "This dashboard already contains 20 pins.")
        chart = view.report.chart if view.report.chart and view.report.chart.query_id == body.query_id else None
        recipe = (record.get("intent") or {}).get("recipe")
        item = Pin(id=uuid4().hex, label=body.label, analysis_id=view.id, query_id=body.query_id,
                   question=view.question, mode=view.mode, source=view.source, created_at=view.created_at,
                   evidence=evidence, chart=chart,
                   filter_question=FILTER_QUESTIONS.get(recipe) if isinstance(recipe, str) else None,
                   kpis=[card for card in view.report.kpis if card.reference.query_id == body.query_id])
        await runtime.store.create(item.id, owner, "pin", item.model_dump(mode="json"))
        return item

    @application.get("/api/dashboard", response_model=list[Pin])
    async def dashboard(runtime: Active, owner: Owner) -> list[Pin]:
        return [Pin.model_validate(record) for record in await runtime.store.recent(owner, "pin")]

    @application.delete("/api/dashboard/{pin_id}", status_code=204)
    async def unpin(pin_id: Identifier, request: Request, runtime: Active, owner: Owner) -> Response:
        await meter(request, runtime, owner)
        if not await runtime.store.take(pin_id, owner, "pin"):
            raise HTTPException(404, "Pin not found.")
        return Response(status_code=204)

    @application.get("/api/analysis/{run}/export/{format}")
    async def export(
        run: Identifier, format: Literal["csv", "sql", "markdown", "pdf", "html"],
        request: Request, runtime: Active, owner: Owner, query: Annotated[Identifier | None, Query()] = None,
    ) -> Response:
        await meter(request, runtime, owner)
        view = AnalysisView.model_validate(await runtime.record(run, owner))
        if not view.report:
            raise HTTPException(404, "No report is available.")
        item = next((item for item in view.report.evidence if query is None or (item.result and item.result.id == query)), None)
        content: str | bytes
        if format == "csv" and item and item.result:
            content, media, extension = csv_export(item), "text/csv", "csv"
        elif format == "sql" and item:
            content, media, extension = sql_export(item), "text/plain", "sql"
        elif format == "markdown":
            content, media, extension = markdown_export(view), "text/markdown", "md"
        elif format == "pdf":
            content, media, extension = await asyncio.to_thread(pdf_export, view), "application/pdf", "pdf"
        elif format == "html" and view.report.chart:
            content, media, extension = await asyncio.to_thread(interactive_chart, view), "text/html", "html"
        else:
            raise HTTPException(404, "This export has no matching evidence.")
        return Response(content, media_type=media, headers={
            "Content-Disposition": f'attachment; filename="querypilot-{run[:8]}.{extension}"',
            "Content-Security-Policy": "sandbox",
        })

    return application


app = create_app()
