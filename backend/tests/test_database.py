import psycopg
import pytest
from app.agents.recipes import EXAMPLES, demo_draft, demo_intent, demo_plan
from app.api.models import AnalysisInput
from app.config import Settings
from app.database.adapter import QueryFailure, create_adapter
from app.tools.query import QueryTools
from sqlalchemy.engine import make_url

pytestmark = pytest.mark.integration


def test_database_role_has_independent_privilege_boundary(database_url):
    dsn = make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as conn:
        assert conn.execute("SHOW default_transaction_read_only").fetchone() == ("on",)
        assert conn.execute("SELECT COUNT(order_id) FROM analytics.orders").fetchone() == (66000,)
        assert conn.execute("SELECT COUNT(order_item_id) FROM analytics.order_items").fetchone() == (120742,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT synthetic_email FROM analytics.customers LIMIT 1")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT name FROM qp_admin.datasets")
        # Inspect ACLs without attempting a mutation.
        assert conn.execute("SELECT has_table_privilege(current_user, 'analytics.orders', 'UPDATE')").fetchone() == (False,)
        assert conn.execute("SELECT has_schema_privilege(current_user, 'qp_state', 'USAGE')").fetchone() == (False,)


async def test_predefined_queries_execute_and_use_real_measures(database_url):
    config = Settings(database_url=database_url)
    adapter = create_adapter(config)
    tools = QueryTools(config, adapter)
    try:
        outputs = {}
        for key, question in EXAMPLES:
            intent = demo_intent(AnalysisInput(question=question))
            for task in demo_plan(intent, True):
                draft = demo_draft(intent, task, config)
                query, data = await tools.execute(draft.sql, draft.params())
                assert query.tables
                assert data.rows, key
                assert data.plan and data.plan.cost is not None
                outputs[task.key] = data
        assert len(outputs["monthly_revenue"].rows) == 12
        assert outputs["south_decline"].rows[0][3] < 0
        assert outputs["weekend"].rows[0][0] == "Weekend"
        assert outputs["weekend"].rows[0][2] > outputs["weekend"].rows[1][2]
    finally:
        await adapter.close()


async def test_hard_cost_and_row_limits(database_url):
    configuration = Settings(database_url=database_url, result_rows=10, approval_cost=1, hard_plan_cost=1)
    adapter = create_adapter(configuration)
    try:
        tools = QueryTools(configuration, adapter)
        with pytest.raises(QueryFailure, match="hard cost"):
            await tools.execute("SELECT COUNT(order_id) FROM orders", {}, approved=True)
        allowed = Settings(database_url=database_url, result_rows=10)
        _, result = await QueryTools(allowed, adapter).execute("SELECT order_id FROM orders ORDER BY order_id", {})
        assert result.row_count == 10 and result.truncated
    finally:
        await adapter.close()
