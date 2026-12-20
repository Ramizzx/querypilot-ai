"""Run measured result-equivalence, workflow, and safety cases."""

import argparse
import asyncio
import json
import math
import secrets
import statistics
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any, cast

from app.agents.models import AnalysisPlan, Draft, Intent, Task
from app.api.models import AnalysisInput, AnalysisView, Report, ResumeInput, Usage
from app.api.runtime import Runtime, runtime_context
from app.config import get_settings
from app.guardrails.sql import PolicyError
from app.semantic_layer.catalog import CATALOG
from pydantic import SecretStr

HERE = Path(__file__).resolve().parent


class ScriptedModel:
    """Supply reviewed SQL. LangGraph and PostgreSQL still execute normally."""

    def __init__(self) -> None:
        self.case: dict = {}

    async def ask(self, schema, instruction, payload):
        case = self.case
        if schema is Intent:
            response = Intent(title="Benchmark question", goal=case["question"], tables=case["tables"])
        elif schema is AnalysisPlan:
            response = AnalysisPlan(tasks=[Task(key="answer", title="Benchmark query", objective=case["question"])])
        elif schema is Draft:
            query = case["sql"] if "safe_error" in payload else case.get("initial_sql", case["sql"])
            response = Draft.from_query(query, case["params"])
        else:
            raise TypeError("Unexpected benchmark model schema.")
        return response, Usage()


def equivalence_rows(columns: list[str], rows: list[list], wanted: list[str]) -> list[list]:
    indices = [columns.index(name) for name in wanted]
    selected = [[round(value, 4) if isinstance(value, float) else value
                 for value in (row[index] for index in indices)] for row in rows]
    return sorted(selected, key=lambda row: json.dumps(row, ensure_ascii=True, sort_keys=True))


def grounded(report: Report) -> bool:
    results = {item.result.id: item.result for item in report.evidence if item.result}
    references = [reference for finding in report.findings for reference in finding.references]
    references += [card.reference for card in report.kpis]
    for reference in references:
        result = results.get(reference.query_id)
        if not result or reference.column not in result.columns or not 0 <= reference.row < len(result.rows):
            return False
        if result.rows[reference.row][result.columns.index(reference.column)] != reference.value:
            return False
    return all(card.value == card.reference.value for card in report.kpis)


async def outcome(runtime: Runtime, owner: str, view: AnalysisView) -> AnalysisView:
    pending = runtime.tasks.get(view.id)
    if pending:
        await pending[1]
    record = await runtime.record(view.id, owner)
    return AnalysisView.model_validate(record)


async def run_case(
    runtime: Runtime, scripted: ScriptedModel, case: dict, model: str | None, expected: dict,
) -> dict[str, Any]:
    started = monotonic()
    family = case["type"]
    result: dict[str, Any] = {"id": case["id"], "type": family, "question": case["question"], "category": case["category"]}
    try:
        if family == "deny_sql":
            try:
                runtime.queries.policy.validate(case["sql"])
                result.update(passed=False, detail="Policy accepted an out-of-scope statement.")
            except PolicyError:
                result["passed"] = True
            return result

        scripted.case = case
        owner = secrets.token_hex(32)
        previous = None
        if family == "followup":
            original = await outcome(runtime, owner, await runtime.start(owner, AnalysisInput(question=case["parent"])))
            if original.status != "completed":
                raise RuntimeError("The prerequisite analysis did not complete.")
            previous = original.id
        request = AnalysisInput(
            question=case["question"], source="live" if family == "query" else "demo",
            model=(model or "controlled") if family == "query" else None, mode=case.get("mode", "quick"),
            previous_id=previous,
        )
        view = await outcome(runtime, owner, await runtime.start(owner, request))
        if family == "clarify":
            if view.status != "clarification":
                result.update(passed=False, detail="Expected a user clarification.")
                return result
            view = await outcome(runtime, owner, await runtime.resume(view.id, owner, ResumeInput(clarification=case["answer"])))
        if family == "deny_request":
            result["passed"] = view.status == "failed" and view.report is None
            if not result["passed"]:
                result["detail"] = "The workflow did not decline an out-of-catalog request."
            return result
        if view.status != "completed" or not view.report:
            result.update(passed=False, execution=False, detail=view.error or f"Final state {view.status}.")
            return result
        report = view.report
        evidence = report.evidence[0]
        result.update(execution=bool(evidence.result), grounded=grounded(report))
        if model and family == "query":
            result["usage"] = report.usage.model_dump()
        if "tables" in case:
            result["schema_match"] = set(evidence.tables) == set(case["tables"])
        if "initial_sql" in case and not model:
            result["recovered"] = any(event.step == "repair" for event in view.events)

        passed = bool(evidence.result) and result["grounded"]
        if "reference_sql" in case and evidence.result:
            _, reference = await runtime.queries.execute(case["reference_sql"], case["params"], approved=True)
            columns = case["compare_columns"]
            reference_rows = equivalence_rows(reference.columns, reference.rows, columns)
            expected[case["id"]] = {"columns": columns, "rows": reference_rows}
            try:
                actual_rows = equivalence_rows(evidence.result.columns, evidence.result.rows, columns)
            except ValueError:
                actual_rows = None
            result["equivalent"] = (
                actual_rows == reference_rows and not evidence.result.truncated and not reference.truncated
            )
            passed &= result["equivalent"]
        if "expected_task" in case:
            passed &= evidence.task == case["expected_task"]
        if "chart" in case:
            passed &= bool(report.chart and report.chart.kind == case["chart"])
        if "includes_table" in case:
            passed &= case["includes_table"] in evidence.tables
        if "expected_end" in case:
            passed &= evidence.filters.get("end_date") == case["expected_end"]
        if "schema_match" in result:
            passed &= result["schema_match"]
        if "recovered" in result:
            passed &= result["recovered"]
        if case["category"] == "root_cause":
            passed &= len(report.evidence) >= 3 and len(report.findings) >= 3
            passed &= any(check.name == "Contribution by category" and check.status == "pass" for check in report.checks)
        result["passed"] = passed
        if not passed:
            result["detail"] = "A result-equivalence, grounding, schema, or workflow assertion differed."
    except Exception as error:
        result.update(passed=False, detail=f"Benchmark could not complete this case ({type(error).__name__}).")
    finally:
        result["latency_ms"] = round((monotonic() - started) * 1000, 1)
    return result


def fraction(cases: list[dict], key: str) -> float | None:
    applicable = [bool(case[key]) for case in cases if key in case]
    return round(statistics.mean(applicable), 4) if applicable else None


def percentile(cases: list[dict], proportion: float) -> float | None:
    if not cases:
        return None
    values = sorted(case["latency_ms"] for case in cases)
    return values[math.ceil(len(values) * proportion) - 1]


async def main(args: argparse.Namespace) -> int:
    config = get_settings()
    if config.dialect != "postgres" or str(config.report_date) != "2026-01-01" or config.fiscal_start_month != 1:
        raise SystemExit("This version of the benchmark requires the seeded database and January fiscal calendar.")
    if args.model and args.model not in config.available_models():
        raise SystemExit("Choose an administrator-configured live model.")
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if args.only:
        cases = [case for case in cases if args.only in case["id"] or args.only == case["category"]]
        if not cases:
            raise SystemExit("No benchmark cases matched.")
    config = config.model_copy(update={"state_url": SecretStr("sqlite+aiosqlite:///:memory:")})
    scripted = ScriptedModel()
    expected: dict = {}
    results: list[dict] = []
    async with runtime_context(config, model_factory=None if args.model else lambda _: cast(Any, scripted)) as runtime:
        await runtime.database.ping()
        for case in cases:
            result = await run_case(runtime, scripted, case, args.model, expected)
            results.append(result)
            if not result["passed"]:
                print(f"FAIL {case['id']}: {result.get('detail', 'Check failed')}", flush=True)
    profile = "Controlled SQL fixture + seeded demo" if not args.model else args.model
    counts = Counter(case["category"] for case in results)
    passed = Counter(case["category"] for case in results if case["passed"])
    model_cases = [case for case in results if case["type"] == "query"]
    executed = [case for case in results if case["type"] in {"query", "demo", "followup", "clarify"}]
    security_cases = [case for case in results if case["type"] == "deny_sql"]
    reported_costs = [case.get("usage", {}).get("estimated_usd") for case in model_cases]
    model_cost = statistics.mean(reported_costs) if reported_costs and all(cost is not None for cost in reported_costs) else None
    summary = {
        "status": "measured", "dataset": CATALOG.dataset, "reference_date": str(config.report_date),
        "date": datetime.now(UTC).date().isoformat(), "model": profile,
        "config": {"dialect": config.dialect, "fiscal_start_month": config.fiscal_start_month,
                   "result_rows": config.result_rows, "statement_ms": config.statement_ms,
                   "backend": "In-process LangGraph with PostgreSQL analytics and SQLite benchmark checkpoints"},
        "metrics": {
            "cases": len(results), "passed": sum(item["passed"] for item in results),
            "execution_success_rate": fraction(executed, "execution"),
            "result_correctness": fraction(results, "equivalent"),
            "numerical_grounding_rate": fraction(results, "grounded"),
            "schema_selection_accuracy": fraction(results, "schema_match"),
            "error_recovery_success_rate": fraction(results, "recovered"),
            "unsafe_query_rejection_rate": fraction(security_cases, "passed"),
            "average_latency_ms": round(statistics.mean(case["latency_ms"] for case in executed), 1) if executed else None,
            "p95_latency_ms": percentile(executed, .95),
            "estimated_cost_per_analysis_usd": model_cost,
        },
        "categories": [{"category": key, "passed": passed[key], "total": counts[key]} for key in sorted(counts)],
        "models": [{
            "model": args.model, "total": len(model_cases), "execution_success_rate": fraction(model_cases, "execution"),
            "result_correctness": fraction(model_cases, "equivalent"), "p95_latency_ms": percentile(model_cases, .95),
            "estimated_cost_per_analysis_usd": model_cost,
        }] if args.model else [],
        "cases": results,
        "limitations": [
            "The default benchmark measures a controlled SQL fixture and seeded analyses. No paid model quality was measured."
            if not args.model else "The configured model was used for query cases. Demo and policy cases remained deterministic.",
            "Latency includes graph checkpoints and reference queries on the measurement machine.",
            "Result equivalence compares bounded returned rows and the declared reference columns.",
        ],
    }
    for path, value in ((args.output, summary), (args.expected, expected)):
        if path:
            Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{summary['metrics']['passed']}/{len(results)} cases passed.")
    return 0 if all(result["passed"] for result in results) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="Explicitly opt in to a configured paid model.")
    parser.add_argument("--only", help="Filter by case ID fragment or category.")
    parser.add_argument("--output")
    parser.add_argument("--expected")
    options = parser.parse_args()
    raise SystemExit(asyncio.run(main(options), loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None))
