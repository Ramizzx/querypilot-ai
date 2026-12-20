from app.config import Settings
from app.database.adapter import Adapter, Plan, QueryFailure, Result
from app.guardrails.sql import PolicyError, Scalar, SQLPolicy, ValidatedQuery


class QueryTools:
    def __init__(self, settings: Settings, adapter: Adapter):
        self.settings = settings
        self.adapter = adapter
        self.policy = SQLPolicy(settings.dialect)

    async def validate(
        self, sql: str, params: dict[str, Scalar], inspect: bool = True, allowed_tables: set[str] | None = None,
    ) -> tuple[ValidatedQuery, Plan | None, bool]:
        query = self.policy.validate(sql, params)
        if allowed_tables is not None and not set(query.tables) <= allowed_tables:
            raise PolicyError("Query references a source outside the selected analysis scope.")
        plan = await self.adapter.inspect(query) if inspect else None
        if plan and plan.cost is not None and plan.cost > self.settings.hard_plan_cost:
            raise QueryFailure("plan_limit", "The estimated plan exceeds the hard cost limit.")
        approval = bool(
            query.complex or (plan and plan.cost is not None and plan.cost >= self.settings.approval_cost)
        )
        return query, plan, approval

    async def execute(
        self, sql: str, params: dict[str, Scalar], approved: bool = False, allowed_tables: set[str] | None = None,
    ) -> tuple[ValidatedQuery, Result]:
        query, plan, approval = await self.validate(sql, params, allowed_tables=allowed_tables)
        if approval and not approved:
            raise QueryFailure("approval_required", "This query requires explicit approval before execution.")
        result = await self.adapter.execute(query, self.settings.result_rows)
        result.plan = plan
        return query, result
