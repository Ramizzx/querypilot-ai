from os import getenv
from secrets import token_urlsafe
from time import monotonic

import pytest
from app.agents.models import AnalysisPlan, Draft, Intent, Task
from app.api.models import Usage
from app.api.queue import AnalysisJob
from app.api.runtime import runtime_context
from app.config import ModelConfig, Settings
from app.database.adapter import Plan, QueryFailure, Result
from app.main import create_app
from httpx import ASGITransport, AsyncClient

OWNER = {"X-QueryPilot-Session": "A" * 43}
OTHER = {"X-QueryPilot-Session": "B" * 43}


class TestAdapter:
    __test__ = False

    def __init__(self, cost=100):
        self.count = 0
        self.cost = cost

    async def ping(self):
        pass

    async def inspect(self, query):
        return Plan(cost=self.cost, estimated_rows=2, operations=["Aggregate", "Seq Scan"])

    async def execute(self, query, cap):
        self.count += 1
        if "broken_value" in query.sql:
            raise QueryFailure("22012", "Division by zero. Use NULLIF for a zero denominator.")
        if "revenue_change" in query.sql:
            return Result(id="b" * 32, columns=["region_name", "previous_revenue", "current_revenue",
                                                "revenue_change", "change_pct", "contribution_pct"],
                          rows=[["South", 1000.0, 700.0, -300.0, -30.0, 100.0]],
                          duration_ms=3, row_count=1, truncated=False)
        if "mom_growth_pct" in query.sql:
            return Result(id="a" * 32, columns=["month", "revenue", "orders", "mom_growth_pct"],
                          rows=[["2025-11-01", 210.0, 1, None], ["2025-12-01", 300.0, 2, 42.86]],
                          duration_ms=3, row_count=2, truncated=False)
        if "average_order_value" in query.sql:
            return Result(id="d" * 32, columns=["net_revenue", "completed_orders", "average_order_value", "return_rate_pct"],
                          rows=[[510.0, 3, 170.0, 2.0]], duration_ms=2, row_count=1, truncated=False)
        return Result(id="c" * 32, columns=["total_orders"], rows=[[66000]], duration_ms=2,
                      row_count=1, truncated=False)

    async def close(self):
        pass


class ControlledModel:
    async def ask(self, schema, instruction, payload):
        if schema is Intent:
            output = Intent(title="Order count", goal="Count all checkouts", tables=["orders"])
        elif schema is AnalysisPlan:
            output = AnalysisPlan(tasks=[Task(key="count_orders", title="Total orders", objective="Find order count")])
        elif "safe_error" in payload:
            assert "Division by zero" in payload["safe_error"]
            output = Draft(sql="SELECT COUNT(*) AS total_orders FROM orders")
        else:
            output = Draft(sql="SELECT SUM(order_id) / (COUNT(*) - COUNT(*)) AS broken_value FROM orders")
        return output, Usage(input_tokens=15, output_tokens=6)


@pytest.fixture
def make_api(tmp_path, monkeypatch):
    def factory(*, cost=100, approval_cost=35000, live=False):
        monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-provider")
        settings = Settings(
            state_url="sqlite+aiosqlite:///" + (tmp_path / "state.db").as_posix(),
            environment="test", live_enabled=live, approval_cost=approval_cost,
            models=[ModelConfig(id="controlled", provider="openai", model="fixture")] if live else [],
        )
        adapter = TestAdapter(cost)
        return create_app(settings, adapter, lambda _: ControlledModel()), adapter
    return factory


async def wait_result(client, key, headers=OWNER):
    response = await client.get(f"/api/analysis/{key}/events", headers=headers)
    assert response.status_code == 200
    assert "event: step" in response.text
    assert "event: state" in response.text
    updated = await client.get(f"/api/analysis/{key}", headers=headers)
    assert updated.status_code == 200
    return updated.json()


async def test_demo_streaming_followup_and_exports(make_api):
    app, adapter = make_api()
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        payload = {"question": "Show monthly revenue trends for the past 12 months."}
        response = await client.post("/api/analysis", json=payload, headers=OWNER)
        assert response.status_code == 202
        run_id = response.json()["id"]
        assert (await client.get(f"/api/analysis/{run_id}", headers=OTHER)).status_code == 404
        result = await wait_result(client, run_id)
        assert result["status"] == "completed", result
        assert result["report"]["chart"]["data"][0]["y"] == [210.0, 300.0]
        key = result["report"]["evidence"][0]["result"]["id"]
        for kind, prefix in (("pdf", b"%PDF"), ("csv", b"month,"), ("markdown", b"# Monthly"), ("html", b"<html>")):
            response = await client.get(f"/api/analysis/{run_id}/export/{kind}", headers=OWNER)
            assert response.status_code == 200 and response.content.startswith(prefix)
        assert (await client.post("/api/dashboard", headers=OWNER, json={
            "analysis_id": run_id, "query_id": key, "label": "Revenue",
        })).status_code == 201
        assert (await client.get("/api/dashboard", headers=OTHER)).json() == []
        follow = (await client.post("/api/analysis", headers=OWNER, json={
            "question": "Turn this into a bar chart.", "previous_id": run_id,
        })).json()
        result = await wait_result(client, follow["id"])
        assert result["report"]["chart"]["kind"] == "bar"
        assert adapter.count >= 3


async def test_clarification_and_approval_resume(make_api):
    app, adapter = make_api(cost=100, approval_cost=50)
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/analysis", headers=OWNER, json={"question": "Why did revenue decline?"})
        key = response.json()["id"]
        result = await wait_result(client, key)
        assert result["status"] == "clarification"
        resumed = await client.post(f"/api/analysis/{key}/resume", headers=OWNER, json={"clarification": "South region"})
        assert resumed.status_code == 202
        paused = await wait_result(client, key)
        assert paused["status"] == "approval"
        assert adapter.count == 0
        denied = await client.post(f"/api/analysis/{key}/resume", headers=OTHER, json={"approve": True})
        assert denied.status_code == 404
        resumed = await client.post(f"/api/analysis/{key}/resume", headers=OWNER, json={"approve": True})
        assert resumed.status_code == 202
        result = await wait_result(client, key)
        assert adapter.count == 1
        assert result["status"] == "approval"


@pytest.mark.integration
async def test_queued_clarification_survives_new_instances(database_url, monkeypatch):
    state_url = getenv("QP_STATE_URL")
    if not state_url:
        pytest.skip("QP_STATE_URL must point to the PostgreSQL state role.")
    settings = Settings(database_url=database_url, state_url=state_url, environment="test",
                        queue_enabled=True, public_demo=True)
    published = []

    async def publish(job: AnalysisJob, retention: int) -> None:
        published.append(job)

    monkeypatch.setattr("app.api.runtime.publish", publish)
    owner = {"X-QueryPilot-Session": token_urlsafe(32)}
    app = create_app(settings)
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        started = await client.post("/api/analysis", json={"question": "Show revenue"}, headers=owner)
        assert started.status_code == 202
        run = started.json()["id"]
        assert (await client.post("/api/analysis", json={"question": "Show revenue"}, headers=owner)).status_code == 409
    assert len(published) == 1
    async with runtime_context(settings) as worker:
        await worker.process(published[0])

    app = create_app(settings)
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get(f"/api/analysis/{run}", headers=OTHER)).status_code == 404
        assert (await client.get("/api/analysis", headers=owner)).json()[0]["status"] == "clarification"
        answer = {"clarification": "Net revenue by month for the last 12 months"}
        assert (await client.post(f"/api/analysis/{run}/resume", json=answer, headers=owner)).status_code == 202
        assert len(published) == 2
        async with runtime_context(settings) as worker:
            await worker.process(published[0])
            await worker.process(published[1])
            await worker.process(published[1])
        completed = await wait_result(client, run, owner)
        assert completed["status"] == "completed", completed
        assert completed["report"]["evidence"][0]["result"]["row_count"] == 12


async def test_repair_reports_verified_sql_and_usage(make_api):
    app, adapter = make_api(live=True)
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/analysis", headers=OWNER, json={
            "question": "Count all orders.", "source": "live", "model": "controlled",
        })
        result = await wait_result(client, response.json()["id"])
        assert result["status"] == "completed", result
        assert any(step["step"] == "repair" for step in result["events"])
        assert result["report"]["evidence"][0]["result"]["rows"] == [[66000]]
        assert result["report"]["usage"] == {"input_tokens": 60, "output_tokens": 24, "estimated_usd": None}
        assert adapter.count == 2


async def test_sql_ticket_session_binding_and_one_time_use(make_api):
    app, adapter = make_api(cost=100, approval_cost=50)
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        good = {"sql": "SELECT COUNT(*) AS total_orders FROM orders"}
        bad = {"sql": "DELETE FROM orders"}
        assert not (await client.post("/api/sql/validate", headers=OWNER, json=bad)).json()["accepted"]
        ticket = (await client.post("/api/sql/validate", headers=OWNER, json=good)).json()["approval_id"]
        assert (await client.post("/api/sql/execute", headers=OWNER, json=good)).status_code == 409
        assert (await client.post("/api/sql/execute", headers=OTHER, json={**good, "approval_id": ticket})).status_code == 409
        once = await client.post("/api/sql/execute", headers=OWNER, json={**good, "approval_id": ticket})
        assert once.status_code == 200
        twice = await client.post("/api/sql/execute", headers=OWNER, json={**good, "approval_id": ticket})
        assert twice.status_code == 409
        assert adapter.count == 1


async def test_cancel_paused_analysis_has_no_execution(make_api):
    app, adapter = make_api()
    async with app.router.lifespan_context(app), AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        start = monotonic()
        key = (await client.post("/api/analysis", headers=OWNER, json={"question": "Show revenue"})).json()["id"]
        assert (await wait_result(client, key))["status"] == "clarification"
        cancelled = await client.delete(f"/api/analysis/{key}", headers=OWNER)
        assert cancelled.json()["status"] == "cancelled"
        assert adapter.count == 0 and monotonic() - start < 15
