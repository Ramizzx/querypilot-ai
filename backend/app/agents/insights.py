from datetime import date

from app.api.models import KPI, Check, Evidence, Finding, Reference, Report, Usage
from app.guardrails.sql import Scalar
from app.semantic_layer.catalog import CATALOG
from app.visualization.charts import PRIORITY, number_kind, numeric, pretty


def _ref(item: Evidence, row: int, column: str) -> Reference:
    assert item.result is not None
    return Reference(query_id=item.result.id, row=row, column=column,
                     value=item.result.rows[row][item.result.columns.index(column)])


def _format(value: Scalar, column: str) -> str:
    if not isinstance(value, (float, int)) or isinstance(value, bool):
        return str(value) if value is not None else "unavailable"
    if column.endswith("_pp"):
        return f"{value:,.2f} percentage points"
    if number_kind(column) == "percent":
        return f"{value:,.2f}%"
    if number_kind(column) == "currency":
        sign = "-" if value < 0 else ""
        return f"{sign}${abs(value):,.2f}"
    return f"{value:,}"


def _month(value: Scalar) -> str:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10]).strftime("%B %Y")
        except ValueError:
            return value
    return str(value)


def verify(evidence: list[Evidence], intended_metrics: list[str]) -> list[Check]:
    checks: list[Check] = []
    for item in evidence:
        result = item.result
        if result is None:
            continue
        if not result.rows:
            checks.append(Check(name=item.title, status="warning", detail="This query returned no rows."))
            continue
        if result.truncated:
            checks.append(Check(name=item.title, status="warning", detail="The result exceeds the displayed row limit."))
        if len({tuple(row) for row in result.rows}) != len(result.rows):
            checks.append(Check(name=item.title, status="warning", detail="Repeated output rows require a grain review."))
        if any(value is None and not (result.columns[index] == "mom_growth_pct" and row_number == 0)
               for row_number, row in enumerate(result.rows) for index, value in enumerate(row)):
            checks.append(Check(name=item.title, status="warning", detail="Null values may indicate a missing period or denominator."))
        for column in result.columns:
            if column in {"return_rate_pct", "retention_pct", "conversion_pct", "stockout_pct"}:
                index = result.columns.index(column)
                if any(numeric(row[index]) and not 0 <= float(str(row[index])) <= 100 for row in result.rows):
                    checks.append(Check(name=item.title, status="warning", detail="A bounded rate falls outside the 0 to 100 percent range."))
        if len(item.tables) > 1 and item.task not in {
            "retention", "campaign_roi", "stock", "conversion", "cac",
        }:
            checks.append(Check(name=item.title, status="warning", detail="Review join cardinality before relying on aggregated totals."))
        for metric in item.metrics:
            if metric not in intended_metrics or metric not in CATALOG.metrics:
                checks.append(Check(name=item.title, status="warning", detail="The query metric needs a definition review."))
    by_key = {item.task: item for item in evidence}
    if "monthly_revenue" in by_key and "period_totals" in by_key:
        series, totals = by_key["monthly_revenue"].result, by_key["period_totals"].result
        if series and totals and series.rows and totals.rows:
            matches = abs(sum(float(row[1] or 0) for row in series.rows) - float(totals.rows[0][0] or 0)) <= .02
            checks.append(Check(name="Period reconciliation", status="pass" if matches else "warning",
                                detail="Monthly revenue matches the independently queried total." if matches else
                                "Monthly revenue and the independently queried total differ."))
    main = by_key.get("south_decline")
    if main and main.result and main.result.rows:
        delta = float(main.result.rows[0][3] or 0)
        for key in ("by_category", "by_segment", "by_product"):
            breakdown = by_key.get(key)
            if breakdown and breakdown.result and breakdown.result.rows:
                result = breakdown.result
                matches = not result.truncated and abs(sum(float(row[3] or 0) for row in result.rows) - delta) <= .02
                checks.append(Check(name=breakdown.title, status="pass" if matches else "warning",
                                    detail="Breakdown reconciles to the overall change." if matches else
                                    "The returned breakdown does not reconcile to the overall change."))
    if evidence and not checks:
        checks.append(Check(name="Result shape", status="pass",
                            detail="Checked output rows, aliases, missing values and bounded rates."))
    return checks


def write_report(
    title: str, evidence: list[Evidence], checks: list[Check], usage_items: list[Usage],
    assumptions: list[str], limitations: list[str], investigate: bool,
) -> Report:
    report = Report(title=title, summary="Validated SQL is ready for review.", evidence=evidence, checks=checks,
                    assumptions=assumptions, limitations=list(limitations))
    if usage_items:
        report.usage = Usage(**{
            field: sum(getattr(item, field) for item in usage_items)
            if all(getattr(item, field) is not None for item in usage_items) else None
            for field in ("input_tokens", "output_tokens", "estimated_usd")
        })
    primary = next((item for item in evidence if item.result and item.result.rows), None)
    if primary is None or primary.result is None:
        if any(item.result for item in evidence):
            report.summary = "The validated query returned no evidence for the selected filters."
        return report

    returned = primary.result
    if primary.task in {"monthly_revenue", "gross_revenue"}:
        latest = _ref(primary, len(returned.rows) - 1, "revenue")
        latest_month = _ref(primary, len(returned.rows) - 1, "month")
        maximum = max(range(len(returned.rows)), key=lambda index: float(returned.rows[index][1] or 0))
        peak = _ref(primary, maximum, "revenue")
        peak_month = _ref(primary, maximum, "month")
        highest = f"The highest month in the selected period was {_month(peak_month.value)} at {_format(peak.value, 'revenue')}."
        report.summary = highest if peak.row == latest.row else (
            f"Revenue reached {_format(latest.value, 'revenue')} in {_month(latest_month.value)}. {highest}"
        )
        report.findings.append(Finding(text=report.summary, references=[latest, latest_month, peak, peak_month]))
    elif primary.task == "conversion":
        first = _ref(primary, 0, "conversion_pct")
        first_month = _ref(primary, 0, "month")
        latest = _ref(primary, len(returned.rows) - 1, "conversion_pct")
        latest_month = _ref(primary, len(returned.rows) - 1, "month")
        report.summary = (
            f"Web conversion was {_format(latest.value, 'conversion_pct')} in {_month(latest_month.value)}, "
            f"compared with {_format(first.value, 'conversion_pct')} in {_month(first_month.value)}."
        ) if len(returned.rows) > 1 else (
            f"Web conversion was {_format(first.value, 'conversion_pct')} in {_month(first_month.value)}."
        )
        report.findings.append(Finding(text=report.summary, references=[first, first_month, latest, latest_month]))
    else:
        y = PRIORITY.get(primary.task)
        if y not in returned.columns:
            y = next((column for column, value in zip(returned.columns, returned.rows[0], strict=True)
                      if numeric(value)), None)
        if y:
            cell = _ref(primary, 0, y)
            label = _ref(primary, 0, returned.columns[0])
            if primary.task == "south_decline":
                comparison = _ref(primary, 0, "change_pct")
                report.summary = f"{label.value} net revenue changed by {_format(cell.value, y)} " \
                                 f"({_format(comparison.value, 'change_pct')}) between the two periods."
                report.findings.append(Finding(text=report.summary, references=[label, cell, comparison]))
            else:
                amount = _format(cell.value, y)
                by_recipe = {
                    "category_decline": f"{label.value} had the largest category decline, with a net revenue change of {amount}.",
                    "campaign_roi": f"{label.value} led observed campaign ROI at {amount}.",
                    "returns_up": f"{label.value} had the largest increase in return rate, up {amount}.",
                    "retention": f"{label.value} led channel retention at {amount} across the comparison windows.",
                    "segment_aov": f"{label.value} had the highest average order value at {amount}.",
                    "stock": f"{label.value} had the most stock snapshots below the reorder point, at {amount}.",
                    "weekend": f"{label.value} had the higher average daily revenue at {amount}.",
                    "regional_revenue": f"{label.value} led the regions with {amount} in net revenue.",
                }
                report.summary = by_recipe.get(primary.task, (
                    f"The query returned {amount} for {pretty(y).lower()}." if len(returned.columns) == 1 else
                    f"{label.value} recorded {amount} in {pretty(y).lower()}."
                ))
                report.findings.append(Finding(text=report.summary, references=[label, cell]))
        else:
            report.summary = "The query returned records matching the selected filters."

    for item in evidence:
        if item.task in {"by_category", "by_segment", "by_product"} and item.result and item.result.rows:
            name = _ref(item, 0, item.result.columns[0])
            change = _ref(item, 0, "revenue_change")
            share = _ref(item, 0, "contribution_pct")
            text = f"{name.value} changed by {_format(change.value, 'revenue_change')}"
            if share.value is not None:
                text += f", representing {_format(share.value, 'contribution_pct')} of the net change"
            report.findings.append(Finding(text=text + ".", references=[name, change, share]))

    totals = next((item for item in evidence if item.task == "period_totals" and item.result and item.result.rows), None)
    card_source = totals or primary
    assert card_source.result is not None
    number_columns = [
        column for column, value in zip(card_source.result.columns, card_source.result.rows[0], strict=True)
        if numeric(value) and (totals or column not in {"contribution_pct", "previous_revenue"})
    ]
    for column in number_columns[:4]:
        ref = _ref(card_source, 0, column)
        report.kpis.append(KPI(label=pretty(column), value=ref.value, format=number_kind(column), reference=ref))
    if investigate:
        report.limitations.append("Contribution is an accounting breakdown. This observational comparison cannot establish causation.")
    if any(item.result and item.result.truncated for item in evidence):
        report.limitations.append("At least one query was capped. Treat rankings and totals derived from returned rows as partial.")
    report.suggestions = ["Break this down by region.", "Compare it with the previous quarter.",
                          "Show only returning customers.", "Turn this into a bar chart."]
    return report
