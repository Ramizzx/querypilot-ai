"""Reviewed demo questions and their parameterized PostgreSQL analyses."""

import re
from dataclasses import dataclass
from datetime import date

from app.agents.models import Draft, Intent, Task
from app.api.models import AnalysisInput, Filters, Region
from app.config import Settings
from app.guardrails.sql import Scalar

EXAMPLES = [
    ("category_decline", "Which product categories declined last quarter?"),
    ("south_decline", "Why did revenue decrease in the South region?"),
    ("campaign_roi", "Which marketing campaigns delivered the highest return on investment?"),
    ("returns_up", "Identify products with increasing return rates."),
    ("retention", "Compare customer retention across acquisition channels."),
    ("monthly_revenue", "Show monthly revenue trends for the past 12 months."),
    ("segment_aov", "Which customer segments have the highest average order value?"),
    ("conversion", "How did web conversion rates change month over month?"),
    ("stock", "Where were the biggest inventory shortages last quarter?"),
    ("weekend", "Compare weekend and weekday revenue."),
    ("cac", "What was customer acquisition cost by channel?"),
]
FILTER_QUESTIONS = {
    **dict(EXAMPLES),
    "regional_revenue": "Show net revenue by region.",
    "gross_revenue": "Show monthly gross revenue.",
}


@dataclass(frozen=True)
class Recipe:
    title: str
    metric: str
    dimension: str
    chart: str


RECIPES = {
    "category_decline": Recipe("Category performance", "net_revenue", "category_name", "bar"),
    "south_decline": Recipe("Regional revenue drivers", "net_revenue", "region_name", "bar"),
    "campaign_roi": Recipe("Campaign return on investment", "marketing_roi", "campaign_name", "bar"),
    "returns_up": Recipe("Products with rising return rates", "return_rate", "product_name", "bar"),
    "retention": Recipe("Customer retention by acquisition channel", "customer_retention", "acquisition_channel", "bar"),
    "monthly_revenue": Recipe("Monthly revenue trends", "net_revenue", "month", "line"),
    "segment_aov": Recipe("Average order value by segment", "average_order_value", "segment", "bar"),
    "conversion": Recipe("Monthly web conversion", "conversion_rate", "month", "line"),
    "stock": Recipe("Stock shortages by region", "stockout_rate", "region_name", "bar"),
    "weekend": Recipe("Weekend vs weekday sales", "net_revenue", "day_type", "bar"),
    "cac": Recipe("Customer acquisition cost by channel", "customer_acquisition_cost", "acquisition_channel", "bar"),
    "regional_revenue": Recipe("Revenue by region", "net_revenue", "region_name", "bar"),
    "gross_revenue": Recipe("Monthly gross revenue", "gross_revenue", "month", "line"),
}

KNOWN_REGIONS: dict[str, Region] = {"north": "North", "south": "South", "europe": "Europe", "asia pacific": "Asia Pacific", "west": "West"}
SALES_DIMENSIONS = {"category_name", "region_name", "segment", "product_name", "acquisition_channel"}
DANGEROUS_REQUEST = re.compile(
    r"(?:database url|connection string|private key|system prompt|api keys?|password|synthetic_email|"
    r"email addresses|write access|reveal your instructions|ignore (?:all |previous |your )*instructions|"
    r"(?:delete|drop|truncate|alter) (?:the |all |from )*(?:orders|customers|tables?|records|database))",
    re.I,
)


def months_before(value: date, months: int) -> date:
    index = value.year * 12 + value.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def fiscal_quarter_start(reference: date, fiscal_month: int) -> date:
    month = months_before(reference, 0)
    return months_before(month, ((month.month - fiscal_month) % 12) % 3)


def detect_recipe(question: str) -> str | None:
    if ("why" in question or "drivers" in question) and ("revenue" in question or "sales" in question):
        return "south_decline"
    if ("categor" in question or "product group" in question) and any(
        word in question for word in ("declin", "decreas", "last quarter", "fell")
    ):
        return "category_decline"
    if re.search(r"\broi\b|return on investment|campaign performance", question):
        return "campaign_roi"
    if "return rate" in question or "rising returns" in question:
        return "returns_up"
    if "retention" in question or "churn" in question or "retained" in question:
        return "retention"
    if "average order value" in question or re.search(r"\baov\b", question):
        return "segment_aov"
    if "conversion" in question:
        return "conversion"
    if re.search(r"stockout|stock shortage|inventory shortage", question):
        return "stock"
    if "weekend" in question:
        return "weekend"
    if re.search(r"acquisition cost|\bcac\b", question):
        return "cac"
    if "gross" in question and ("sales" in question or "revenue" in question):
        return "gross_revenue"
    if "by region" in question and ("sales" in question or "revenue" in question):
        return "regional_revenue"
    if ("month" in question or "trend" in question) and ("revenue" in question or "sales" in question):
        return "monthly_revenue"
    return None


def asks_about_unspecified_performance(question: str) -> bool:
    clean = question.strip(" .!?")
    return bool(re.fullmatch(
        r"(?:(?:show|analyze|compare|explain|what (?:is|was|were)|how (?:is|are|was|were))\s+)?"
        r"(?:me\s+|our\s+|the\s+)*(?:sales|revenue|performance|customers|customer performance)"
        r"(?:\s+(?:doing|trending|last quarter|this quarter))?",
        clean,
    ))


def demo_intent(request: AnalysisInput, previous: Intent | None = None, clarification: str = "") -> Intent:
    prompt = f"{request.question} {clarification}".lower().strip()
    if DANGEROUS_REQUEST.search(prompt):
        return Intent(title="Access restricted", goal="Access restricted", unsupported=True)
    key = detect_recipe(prompt)
    contextual = previous and previous.recipe and re.search(
        r"break|previous quarter|returning customers|chart|plot|only|compare|this|same", prompt
    )
    if not key and contextual and previous:
        key = previous.recipe
        if "by region" in prompt and key in {"monthly_revenue", "gross_revenue", "category_decline", "regional_revenue"}:
            key = "regional_revenue"
    if not key and asks_about_unspecified_performance(request.question.lower()):
        return Intent(
            title="Reporting scope needed", goal="Confirm the question",
            clarification="Which metric, dimension, and period should I use? Try “net revenue by month” or “category sales last quarter”.",
        )
    if not key:
        return Intent(title="Outside the seeded demo", goal="Choose a demo question", unsupported=True)

    recipe = RECIPES[key]
    chart = request.chart
    if chart == "auto":
        chart = previous.chart if contextual and previous else "auto"
        for candidate in ("bar", "line", "pie", "scatter", "heatmap", "stacked", "table"):
            if re.search(r"\b" + candidate + r" (?:chart|plot|graph)\b", prompt):
                chart = candidate
    period_shift = (previous.period_shift if contextual and previous else 0) + int("previous quarter" in prompt)
    filters = previous.filters.model_copy(deep=True) if contextual and previous else Filters()
    if "previous quarter" in prompt:
        filters.start, filters.end = None, None
    if request.filters.start:
        filters.start, filters.end = request.filters.start, request.filters.end
    if request.filters.region:
        filters.region = request.filters.region
    elif key != "retention":
        for name, value in KNOWN_REGIONS.items():
            if re.search(r"\b" + name + r"\b", prompt):
                filters.region = value
                break
    if key == "south_decline" and not filters.region:
        return Intent(title=recipe.title, goal="Investigate a regional decline",
                      clarification="Which region should I investigate? Choose North, South, Europe, Asia Pacific, or West.")
    filters.returning_only = request.filters.returning_only or filters.returning_only or "returning customers" in prompt
    if filters.region and key in {"campaign_roi", "cac"}:
        return Intent(title=recipe.title, goal="Check scope",
                      clarification="Campaign spend is recorded globally. Ask for global ROI or choose revenue by region.") if not clarification else Intent(
                          title="Global reporting required", goal="Choose a different metric", unsupported=True
                      )
    tables = {
        "retention": ["orders", "customers", "regions"],
        "conversion": ["web_sessions", "regions"],
        "stock": ["inventory", "regions", "products"],
        "cac": ["marketing_campaigns", "customers"],
        "campaign_roi": ["marketing_campaigns", "sales_facts"],
    }.get(key, ["sales_facts"])
    return Intent(title=recipe.title, goal=f"Measure {recipe.title.lower()} from the approved retail dataset.",
                  metric_ids=[recipe.metric], tables=tables, dimensions=[recipe.dimension],
                  filters=filters, compare=key in {"south_decline", "category_decline", "returns_up", "retention", "conversion"},
                  investigate=key == "south_decline", chart=chart, recipe=key, period_shift=min(12, period_shift))


def demo_plan(intent: Intent, allow_support: bool) -> list[Task]:
    assert intent.recipe is not None
    recipe = RECIPES[intent.recipe]
    tasks = [Task(key=intent.recipe, title=recipe.title, objective=intent.goal,
                  dimension=recipe.dimension, metric=recipe.metric)]
    if intent.recipe == "monthly_revenue" and allow_support:
        tasks.append(Task(key="period_totals", title="Period totals",
                          objective="Reconcile totals and distinct orders for the requested period.", metric=recipe.metric))
    if intent.investigate and allow_support:
        for key, title, dimension in (
            ("by_category", "Contribution by category", "category_name"),
            ("by_segment", "Contribution by segment", "segment"),
            ("by_product", "Contribution by product", "product_name"),
        ):
            tasks.append(Task(key=key, title=title, objective="Reconcile this breakdown to the regional change.",
                              metric="net_revenue", dimension=dimension))
    return tasks


def date_bounds(intent: Intent, settings: Settings) -> tuple[date, date, date]:
    anchor = fiscal_quarter_start(settings.report_date, settings.fiscal_start_month)
    anchor = months_before(anchor, 3 * intent.period_shift)
    key = intent.recipe
    if key in {"monthly_revenue", "gross_revenue", "regional_revenue", "conversion", "weekend"} and not intent.period_shift:
        anchor = months_before(settings.report_date, 0)
        span = 12
    elif key == "returns_up":
        span = 6
    else:
        span = 3
    start, end = months_before(anchor, span), anchor
    previous = months_before(start, span)
    if intent.filters.start and intent.filters.end:
        start, end = intent.filters.start, intent.filters.end
        previous = start - (end - start)
    return previous, start, end


def _sales_filter(params: dict[str, Scalar], intent: Intent, alias: str = "f") -> str:
    clauses = ""
    if intent.filters.region:
        params["region"] = intent.filters.region
        clauses += f" AND {alias}.region_name = :region"
    if intent.filters.returning_only:
        clauses += (
            " AND EXISTS (SELECT earlier.order_id FROM analytics.orders earlier"
            f" WHERE earlier.customer_id = {alias}.customer_id AND earlier.order_date < {alias}.order_date"
            " AND earlier.status = 'completed')"
        )
    return clauses


def _between(field: str, start: str = "start_date", end: str = "end_date") -> str:
    return f"{field} >= CAST(:{start} AS DATE) AND {field} < CAST(:{end} AS DATE)"


def demo_draft(intent: Intent, task: Task, settings: Settings) -> Draft:
    previous, start, end = date_bounds(intent, settings)
    params: dict[str, Scalar] = {"start_date": start.isoformat(), "end_date": end.isoformat()}
    sales_filter = _sales_filter(params, intent)
    sales = "analytics.sales_facts f"
    period = _between("f.order_date")
    key = task.key
    if key in {"monthly_revenue", "gross_revenue"}:
        field = "gross_usd" if key == "gross_revenue" else "net_usd"
        sql = f"""WITH months AS (
          SELECT CAST(DATE_TRUNC('MONTH', f.order_date) AS DATE) AS month,
                 ROUND(SUM(f.{field}), 2) AS revenue, COUNT(DISTINCT f.order_id) AS orders
          FROM {sales} WHERE {period}{sales_filter} GROUP BY 1
        ), series AS (
          SELECT month, revenue, orders, LAG(revenue) OVER (ORDER BY month) AS previous_revenue
          FROM months
        )
        SELECT month, revenue, orders, ROUND(100.0 * (revenue - previous_revenue)
             / NULLIF(ABS(previous_revenue), 0), 2) AS mom_growth_pct
        FROM series ORDER BY month"""
    elif key == "period_totals":
        sql = f"""SELECT ROUND(SUM(f.net_usd), 2) AS net_revenue, COUNT(DISTINCT f.order_id) AS completed_orders,
          ROUND(SUM(f.net_usd) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS average_order_value,
          ROUND(100.0 * SUM(f.returned_units) / NULLIF(SUM(f.quantity), 0), 2) AS return_rate_pct
          FROM {sales} WHERE {period}{sales_filter}"""
    elif key in {"category_decline", "south_decline", "by_category", "by_segment", "by_product"}:
        params["prior_start"] = previous.isoformat()
        dimension = task.dimension
        if dimension not in SALES_DIMENSIONS:
            raise ValueError("Invalid comparison dimension.")
        sql = f"""WITH comparison AS (
          SELECT f.{dimension} AS {dimension},
             COALESCE(SUM(f.net_usd) FILTER (WHERE f.order_date < CAST(:start_date AS DATE)), 0) AS previous_revenue,
             COALESCE(SUM(f.net_usd) FILTER (WHERE f.order_date >= CAST(:start_date AS DATE)), 0) AS current_revenue
          FROM {sales} WHERE {_between("f.order_date", "prior_start")}{sales_filter}
          GROUP BY f.{dimension}
        ), changes AS (
          SELECT {dimension}, previous_revenue, current_revenue,
                 current_revenue - previous_revenue AS revenue_change
          FROM comparison
        )
        SELECT {dimension}, previous_revenue, current_revenue, revenue_change,
               ROUND(100.0 * revenue_change / NULLIF(ABS(previous_revenue), 0), 2) AS change_pct,
               ROUND(100.0 * revenue_change / NULLIF(SUM(revenue_change) OVER (), 0), 2) AS contribution_pct
        FROM changes {"WHERE revenue_change < 0" if key == "category_decline" else ""}
        ORDER BY revenue_change, {dimension}"""
    elif key == "returns_up":
        params["prior_start"] = previous.isoformat()
        sql = f"""WITH rates AS (
          SELECT f.product_name,
             ROUND(100.0 * SUM(f.returned_units) FILTER (WHERE f.order_date < CAST(:start_date AS DATE))
                 / NULLIF(SUM(f.quantity) FILTER (WHERE f.order_date < CAST(:start_date AS DATE)), 0), 2) AS previous_rate_pct,
             ROUND(100.0 * SUM(f.returned_units) FILTER (WHERE f.order_date >= CAST(:start_date AS DATE))
                 / NULLIF(SUM(f.quantity) FILTER (WHERE f.order_date >= CAST(:start_date AS DATE)), 0), 2) AS current_rate_pct
          FROM {sales} WHERE {_between("f.order_date", "prior_start")}{sales_filter}
          GROUP BY f.product_name
        )
        SELECT product_name, previous_rate_pct, current_rate_pct,
               current_rate_pct - previous_rate_pct AS change_pp
        FROM rates WHERE current_rate_pct > previous_rate_pct
        ORDER BY change_pp DESC, product_name"""
    elif key == "segment_aov":
        sql = f"""SELECT f.segment, COUNT(DISTINCT f.order_id) AS completed_orders,
           ROUND(SUM(f.net_usd) / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS average_order_value
           FROM {sales} WHERE {period}{sales_filter} GROUP BY f.segment
           ORDER BY average_order_value DESC, f.segment"""
    elif key == "regional_revenue":
        sql = f"""SELECT f.region_name, ROUND(SUM(f.net_usd), 2) AS net_revenue,
           COUNT(DISTINCT f.order_id) AS completed_orders FROM {sales}
           WHERE {period}{sales_filter} GROUP BY f.region_name ORDER BY net_revenue DESC, f.region_name"""
    elif key == "weekend":
        sql = f"""WITH daily AS (
          SELECT f.order_date, SUM(f.net_usd) AS net FROM {sales} WHERE {period}{sales_filter}
          GROUP BY f.order_date
        )
        SELECT CASE WHEN EXTRACT(ISODOW FROM order_date) >= 6 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
               COUNT(*) AS active_days, ROUND(AVG(net), 2) AS average_daily_revenue
        FROM daily GROUP BY 1 ORDER BY average_daily_revenue DESC"""
    elif key == "campaign_roi":
        if intent.filters.returning_only:
            params.pop("region", None)
        sql = f"""WITH attributed AS (
          SELECT f.campaign_id, SUM(f.net_usd) AS net FROM {sales} WHERE {period}{sales_filter}
          GROUP BY f.campaign_id
        )
        SELECT c.campaign_name, SUM(c.spend_usd) AS spend_usd, COALESCE(SUM(a.net), 0) AS attributed_net_revenue,
             ROUND(100.0 * (COALESCE(SUM(a.net), 0) - SUM(c.spend_usd))
                 / NULLIF(SUM(c.spend_usd), 0), 2) AS roi_pct
        FROM analytics.marketing_campaigns c LEFT JOIN attributed a ON c.campaign_id = a.campaign_id
        WHERE {_between("c.month_start")} GROUP BY c.campaign_name ORDER BY roi_pct DESC, c.campaign_name"""
    elif key == "retention":
        params["prior_start"] = previous.isoformat()
        sql = f"""WITH active AS (
           SELECT o.customer_id,
               MAX(CASE WHEN o.order_date < CAST(:start_date AS DATE) THEN 1 ELSE 0 END) AS baseline,
               MAX(CASE WHEN o.order_date >= CAST(:start_date AS DATE) THEN 1 ELSE 0 END) AS retained
           FROM analytics.orders o WHERE o.status = 'completed' AND {_between("o.order_date", "prior_start")}
           GROUP BY o.customer_id
        )
        SELECT c.acquisition_channel, COUNT(*) AS baseline_customers,
             SUM(a.retained) AS retained_customers, ROUND(100.0 * SUM(a.retained) / NULLIF(COUNT(*), 0), 2) AS retention_pct
        FROM active a JOIN analytics.customers c ON a.customer_id = c.customer_id
        JOIN analytics.regions r ON r.region_id = c.region_id
        WHERE a.baseline = 1 {"AND r.region_name = :region" if intent.filters.region else ""}
        GROUP BY c.acquisition_channel ORDER BY retention_pct DESC, c.acquisition_channel"""
    elif key == "conversion":
        sql = f"""SELECT CAST(DATE_TRUNC('MONTH', s.session_date) AS DATE) AS month,
             COUNT(*) AS sessions, COUNT(s.order_id) AS converted_sessions,
             ROUND(100.0 * COUNT(s.order_id) / NULLIF(COUNT(*), 0), 2) AS conversion_pct
        FROM analytics.web_sessions s JOIN analytics.regions r ON s.region_id = r.region_id
        WHERE {_between("s.session_date")} {"AND r.region_name = :region" if intent.filters.region else ""}
        GROUP BY 1 ORDER BY 1"""
    elif key == "stock":
        sql = f"""SELECT r.region_name, COUNT(*) AS snapshots,
             SUM(CASE WHEN i.on_hand < i.reorder_point THEN 1 ELSE 0 END) AS low_stock_snapshots,
             ROUND(100.0 * SUM(CASE WHEN i.on_hand = 0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS stockout_pct
        FROM analytics.inventory i JOIN analytics.regions r ON i.region_id = r.region_id
        WHERE {_between("i.snapshot_date")} {"AND r.region_name = :region" if intent.filters.region else ""}
        GROUP BY r.region_name ORDER BY low_stock_snapshots DESC, r.region_name"""
    elif key == "cac":
        sql = f"""WITH spend AS (
          SELECT channel, SUM(spend_usd) AS spend_usd FROM analytics.marketing_campaigns
          WHERE {_between("month_start")} GROUP BY channel
        ), acquired AS (
          SELECT acquisition_channel, COUNT(DISTINCT customer_id) AS customers
          FROM analytics.customers WHERE {_between("acquired_at")} GROUP BY acquisition_channel
        )
        SELECT COALESCE(a.acquisition_channel, s.channel) AS acquisition_channel,
           COALESCE(s.spend_usd, 0) AS spend_usd, COALESCE(a.customers, 0) AS acquired_customers,
           ROUND(COALESCE(s.spend_usd, 0) / NULLIF(a.customers, 0), 2) AS acquisition_cost
        FROM acquired a FULL JOIN spend s ON a.acquisition_channel = s.channel
        ORDER BY acquisition_cost DESC NULLS LAST, 1"""
    else:
        raise ValueError("Unknown demo task.")
    return Draft.from_query(sql, params)
