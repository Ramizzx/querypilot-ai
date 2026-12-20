import json
from typing import Literal

import plotly.graph_objects as go
import plotly.io as pio

from app.api.models import Chart, ChartKind, Evidence
from app.guardrails.sql import Scalar

PRIORITY = {
    "category_decline": "revenue_change", "south_decline": "revenue_change",
    "campaign_roi": "roi_pct", "returns_up": "change_pp", "segment_aov": "average_order_value",
    "retention": "retention_pct", "conversion": "conversion_pct", "stock": "low_stock_snapshots",
    "weekend": "average_daily_revenue", "cac": "acquisition_cost", "regional_revenue": "net_revenue",
    "monthly_revenue": "revenue", "gross_revenue": "revenue",
    "by_category": "revenue_change", "by_segment": "revenue_change", "by_product": "revenue_change",
}
BLUE = "#3177e8"
GRAPHITE = "#7e94b5"


def numeric(value: Scalar) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number_kind(column: str) -> Literal["percent", "currency", "number"]:
    if column.endswith(("_pct", "_pp", "_rate")):
        return "percent"
    if any(term in column for term in ("usd", "revenue", "value", "cost", "spend", "refund")):
        return "currency"
    return "number"


def pretty(column: str) -> str:
    labels = {
        "net_revenue": "Net revenue", "mom_growth_pct": "MoM growth",
        "previous_revenue": "Previous period", "current_revenue": "Current period",
        "change_pp": "Change (pp)", "average_order_value": "Average order value",
        "return_rate_pct": "Return rate", "completed_orders": "Completed orders", "roi_pct": "ROI",
    }
    return labels.get(column, column.removesuffix("_usd").removesuffix("_pct").replace("_", " ").capitalize())


def make_chart(item: Evidence, preference: ChartKind = "auto") -> Chart | None:
    result = item.result
    if not result or preference == "table" or not result.rows or len(result.columns) < 2:
        return None

    rows = result.rows[:60]
    numbers = [
        index for index in range(len(result.columns))
        if any(numeric(row[index]) for row in rows)
        and all(row[index] is None or numeric(row[index]) for row in rows)
    ]
    dimensions = [index for index in range(len(result.columns)) if index not in numbers]
    if not numbers or (not dimensions and len(numbers) < 2):
        return None
    preferred = PRIORITY.get(item.task)
    y_index = result.columns.index(preferred) if preferred in result.columns else numbers[0]
    if y_index not in numbers:
        y_index = numbers[0]
    column = result.columns[y_index]
    time_axis = next((index for index in dimensions if result.columns[index] in {"month", "date", "day", "order_date"}), None)
    x_index = time_axis if time_axis is not None else dimensions[0] if dimensions else numbers[0]
    kind: ChartKind = ("line" if time_axis is not None else "bar") if preference == "auto" else preference
    if item.task == "south_decline" and len(rows) == 1 and preference == "auto":
        kind = "bar"
        values = [rows[0][result.columns.index(key)] for key in ("previous_revenue", "current_revenue")]
        x_axis: list = ["Previous period", "Current period"]
        title = item.title
        column = "net_revenue"
    else:
        x_axis = [row[x_index] for row in rows]
        values = [row[y_index] for row in rows]
        title = item.title

    suffix = "%" if column.endswith("_pct") else " pp" if column.endswith("_pp") else ""
    prefix = "$" if number_kind(column) == "currency" else ""
    fmt = prefix + "%{y:,.2f}" + suffix
    hover = "%{x}<br>" + fmt + "<extra></extra>"
    layout: dict = {
        "autosize": True, "margin": {"l": 64, "r": 18, "t": 12, "b": 42},
        "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": "Geist, system-ui, sans-serif", "size": 11, "color": "#637186"},
        "xaxis": {"showgrid": False, "automargin": True, "ticks": ""},
        "yaxis": {"gridcolor": "#e9edf2", "zerolinecolor": "#d7dfe9", "ticks": "",
                  "tickprefix": prefix, "ticksuffix": suffix, "automargin": True},
        "hoverlabel": {"bgcolor": "#15213a", "font": {"color": "#fff"}},
        "showlegend": False,
    }
    traces: list = []
    if kind == "pie":
        if (len(rows) > 7 or time_axis is not None or number_kind(column) == "percent"
                or "average" in column or "cost" in column
                or not all(isinstance(value, (int, float)) and value >= 0 for value in values)
                or not any(values)):
            return make_chart(item, "bar")
        traces = [go.Pie(labels=x_axis, values=values, hole=.55, textinfo="percent", sort=False,
                         marker={"colors": [BLUE, "#5b94f1", "#89b4fc", GRAPHITE, "#a5b6ce", "#467dcc", "#d3dcee"]})]
        layout["showlegend"] = True
    elif kind == "scatter":
        alternatives = [index for index in numbers if index != y_index]
        if not alternatives:
            return make_chart(item, "bar")
        traces = [go.Scatter(x=[row[alternatives[0]] for row in rows], y=[row[y_index] for row in rows],
                             text=[row[x_index] for row in rows], mode="markers",
                             marker={"color": BLUE, "size": 9}, hovertemplate="%{text}<br>" + fmt + "<extra></extra>")]
        layout["xaxis"]["title"] = pretty(result.columns[alternatives[0]])
    elif kind == "stacked":
        categories = next((index for index in dimensions if index != x_index), None)
        if categories is None:
            return make_chart(item, "bar")
        groups = list(dict.fromkeys(str(row[categories]) for row in rows))
        pairs = [(row[x_index], str(row[categories])) for row in rows]
        if not 1 < len(groups) <= 8 or len(set(pairs)) != len(pairs):
            return make_chart(item, "bar")
        positions = list(dict.fromkeys(row[x_index] for row in rows))
        grid = dict(zip(pairs, [row[y_index] for row in rows], strict=True))
        traces = [go.Bar(x=positions, y=[grid.get((position, group)) for position in positions],
                         name=group, hovertemplate=hover) for group in groups]
        layout.update({"barmode": "relative", "showlegend": True, "colorway": [BLUE, GRAPHITE, "#94b9fa"]})
    elif kind == "heatmap":
        comparable = [index for index in numbers if number_kind(result.columns[index]) == number_kind(column)][:6]
        traces = [go.Heatmap(x=[row[x_index] for row in rows],
                             y=[pretty(result.columns[index]) for index in comparable],
                             z=[[row[index] for row in rows] for index in comparable],
                             colorscale=[[0, "#e8f0ff"], [1, BLUE]])]
    elif kind == "line":
        traces = [go.Scatter(x=x_axis, y=values, mode="lines+markers", line={"color": BLUE, "width": 3},
                             fill="tozeroy", fillcolor="rgba(49,119,232,0.10)",
                             marker={"size": 7, "color": "#fff", "line": {"color": BLUE, "width": 2}},
                             hovertemplate=hover, name=pretty(column))]
    else:
        traces = [go.Bar(x=x_axis, y=values, marker={"color": [BLUE if not isinstance(value, (int, float))
                                                             or value >= 0 else GRAPHITE for value in values]},
                         hovertemplate=hover, name=pretty(column))]
        layout["bargap"] = .36
    figure = json.loads(pio.to_json(go.Figure(data=traces, layout=layout), validate=True))
    figure["layout"].pop("template", None)
    return Chart(kind=kind, title=title, query_id=result.id, data=figure["data"], layout=figure["layout"])
