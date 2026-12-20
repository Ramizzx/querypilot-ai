"use client";

import { Check, CircleAlert, FlaskConical, Gauge, GitBranch } from "lucide-react";
import { useEffect, useState } from "react";
import { api, labelCode, numberText, replayOnly } from "@/lib/api";
import type { Evaluation } from "@/lib/types";

const featured = [
  ["execution_success_rate", "Execution success", "percent"],
  ["result_correctness", "Result equivalence", "percent"],
  ["unsafe_query_rejection_rate", "Unsafe query rejection", "percent"],
  ["p95_latency_ms", "P95 latency", "milliseconds"],
] as const;

function metric(value: number | null | undefined, units: string) {
  return value === null || value === undefined ? "Unmeasured"
    : units === "percent" ? numberText(value * 100, "percent") : numberText(value) + (units === "milliseconds" ? " ms" : "");
}

export function EvaluationView() {
  const [report, setReport] = useState<Evaluation>();
  const [filter, setFilter] = useState("all");
  useEffect(() => {
    const fetchReport = replayOnly ? fetch("/replay/evaluations.json").then((response) => {
      if (!response.ok) throw new Error("No measured snapshot is available.");
      return response.json() as Promise<Evaluation>;
    }) : api<Evaluation>("/evaluations");
    fetchReport.then(setReport).catch(() => setReport({ status: "unavailable", message: "No measured benchmark snapshot is available." }));
  }, []);
  const cases = report?.cases?.filter((item) => filter === "all" || (filter === "failed" ? !item.passed : item.category === filter));
  return <main className="page-content" id="main">
    <div className="section-context"><FlaskConical size={15} /> Quality engineering</div>
    <h1>Evaluation dashboard</h1><p className="page-description">Measured result equivalence, SQL safety, and end-to-end latency on the synthetic benchmark.</p>
    {report?.metrics ? <>
      <div className="eval-run"><GitBranch size={16} /><strong>{report.model}</strong><span>{report.dataset} · {report.date} · {report.cases?.length ?? 0} cases</span></div>
      <div className="kpi-grid">{featured.map(([key, name, units]) => <div className="kpi-card" key={key}><div className="kpi-label">{name}</div>
        <strong>{metric(report.metrics?.[key], units)}</strong></div>)}</div>
      <div className="eval-grid">
        <section className="surface eval-breakdown"><div className="surface-heading"><h2><Gauge size={16} /> By test category</h2></div>
          {report.categories?.map((item) => <div className="eval-progress" key={item.category}>
            <span>{labelCode(item.category)}</span><progress max={item.total} value={item.passed} /><strong>{item.passed}/{item.total}</strong>
          </div>)}
        </section>
        <section className="surface eval-breakdown"><div className="surface-heading"><h2>Additional measurements</h2></div>
          <dl className="settings-list">
            <div><dt>Numerical grounding</dt><dd>{metric(report.metrics.numerical_grounding_rate, "percent")}</dd></div>
            <div><dt>Schema selection accuracy</dt><dd>{metric(report.metrics.schema_selection_accuracy, "percent")}</dd></div>
            <div><dt>Error recovery</dt><dd>{metric(report.metrics.error_recovery_success_rate, "percent")}</dd></div>
            <div><dt>Average latency</dt><dd>{metric(report.metrics.average_latency_ms, "milliseconds")}</dd></div>
          </dl>
        </section>
      </div>
      <section className="surface table-card"><div className="surface-heading"><h2>Model comparison</h2></div>
        {report.models?.length ? <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Model</th><th>Sample</th><th>Execution</th><th>Equivalence</th><th>P95</th><th>Estimated cost</th></tr></thead><tbody>
          {report.models.map((item) => <tr key={item.model}><td>{item.model}</td><td>{item.total}</td><td>{metric(item.execution_success_rate, "percent")}</td>
            <td>{metric(item.result_correctness, "percent")}</td><td>{metric(item.p95_latency_ms, "milliseconds")}</td>
            <td>{item.estimated_cost_per_analysis_usd === null ? "Unmeasured" : "$" + item.estimated_cost_per_analysis_usd.toFixed(4)}</td></tr>)}
        </tbody></table></div> : <p className="padded muted">No paid-provider comparison has been measured.</p>}
      </section>
      <section className="surface table-card"><div className="surface-heading"><h2>Case results</h2><select className="plain-select" value={filter} aria-label="Filter case results" onChange={(event) => setFilter(event.target.value)}>
        <option value="all">All cases</option><option value="failed">Failures</option>{report.categories?.map((item) => <option key={item.category} value={item.category}>{labelCode(item.category)}</option>)}</select></div>
        <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Question or check</th><th>Category</th><th>Outcome</th><th>Latency</th></tr></thead><tbody>
          {cases?.map((item) => <tr key={item.id}><td>{item.question}{item.detail && <small className="case-detail">{item.detail}</small>}</td><td>{labelCode(item.category)}</td>
            <td>{item.passed ? <span className="text-chip green-text"><Check size={13} /> Pass</span> : <span className="text-chip danger-text"><CircleAlert size={13} /> Fail</span>}</td><td>{metric(item.latency_ms, "milliseconds")}</td></tr>)}
        </tbody></table>{!cases?.length && <p className="padded muted">No cases match this filter.</p>}</div>
      </section>
      {report.limitations?.map((item) => <p className="table-note" key={item}>{item}</p>)}
    </> : <section className="surface empty-analysis"><div className="empty-analysis-icon"><FlaskConical size={25} /></div>
      <h2>{report ? "Measurements unavailable" : "Loading benchmark"}</h2><p>{report?.message ?? "Reading the measured evaluation artifact."}</p></section>}
  </main>;
}
