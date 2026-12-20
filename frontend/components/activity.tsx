"use client";

import {
  Activity as ActivityIcon, Check, ChevronDown, CircleAlert, Clock3, Code2, Database,
  FileSearch2, LoaderCircle, ShieldCheck,
} from "lucide-react";
import type { Analysis, Evidence } from "@/lib/types";
import { labelCode, numberText } from "@/lib/api";

export type RailTab = "activity" | "sql" | "evidence";

export function ActivityRail({
  analysis, evidence, setEvidence, tab, setTab, preview,
}: {
  analysis: Analysis | null;
  evidence: Evidence | undefined;
  setEvidence: (value: string) => void;
  tab: RailTab;
  setTab: (value: RailTab) => void;
  preview: boolean;
}) {
  const report = analysis?.report;
  const events = [...new Map(analysis?.events.map((item) => [item.step, item])).values()];
  const executions = report?.evidence.filter((item) => item.result) ?? [];
  const rows = executions.reduce((total, item) => total + (item.result?.row_count ?? 0), 0);
  return (
    <aside className="activity-rail" aria-label="Agent activity">
      <div className="activity-heading">
        <div className="activity-title"><span className="activity-icon"><ActivityIcon size={16} /></span><h2>Agent activity</h2></div>
        <span className={"small-status " + (analysis?.status === "completed" ? "status-complete" : "")}>
          {analysis?.status === "completed" ? <Check size={12} /> : analysis?.status === "running" ? <LoaderCircle size={12} className="spin" /> : null}
          {preview ? "Replay" : analysis?.status === "completed" ? "Complete" : analysis?.status === "running" ? "Live" : analysis?.status === "approval" || analysis?.status === "clarification" ? "Paused" : "Ready"}
        </span>
      </div>
      <div className="rail-tabs" aria-label="Analysis details">
        <button className={tab === "activity" ? "active" : ""} onClick={() => setTab("activity")}>Activity</button>
        <button className={tab === "sql" ? "active" : ""} onClick={() => setTab("sql")}>SQL</button>
        <button className={tab === "evidence" ? "active" : ""} onClick={() => setTab("evidence")}>Evidence</button>
      </div>
      {tab === "activity" && <>
        {events.length ? <ol className="timeline">
          {events.map((step) => <li key={step.step}>
            <span className={"timeline-marker timeline-" + step.status}>
              {step.status === "done" ? <Check size={12} /> : step.status === "error" ? <CircleAlert size={12} /> : step.status === "waiting" ? <Clock3 size={12} /> : <LoaderCircle size={12} className="spin" />}
            </span>
            <div><strong>{step.label}</strong>{step.detail && <small title={step.detail}>{step.detail}</small>}</div>
            {step.duration_ms !== null && <time>{step.duration_ms < 1 ? "<1" : Math.round(step.duration_ms)} ms</time>}
          </li>)}
        </ol> : <div className="rail-empty"><ActivityIcon size={20} />Execution steps appear here when you ask a question.</div>}
        {executions.length > 0 && <div className="rail-metrics">
          <div className="rail-label">Execution details</div>
          <dl>
            <div><dt><ShieldCheck size={14} /> SQL policy</dt><dd className="green-text">Validated</dd></div>
            <div><dt><Code2 size={14} /> Queries executed</dt><dd>{executions.length}</dd></div>
            <div><dt><Database size={14} /> Rows returned</dt><dd>{numberText(rows)}</dd></div>
            {analysis?.duration_ms !== null && analysis?.duration_ms !== undefined && <div><dt><Clock3 size={14} /> Analysis time</dt><dd>{numberText(analysis.duration_ms)} ms</dd></div>}
          </dl>
        </div>}
      </>}
      {tab !== "activity" && (report?.evidence.length ? <div className="rail-content">
        <label className="field-label" htmlFor="rail-query">Supporting query</label>
        <div className="select-wrap"><select id="rail-query" value={evidence?.task ?? ""} onChange={(event) => setEvidence(event.target.value)}>
          {report.evidence.map((item) => <option key={item.task} value={item.task}>{item.title}</option>)}
        </select><ChevronDown size={14} /></div>
        {evidence && tab === "sql" && <>
          <div className="text-chip green-text"><ShieldCheck size={14} />Validated read-only SQL</div>
          <pre className="rail-sql"><code>{evidence.sql}</code></pre>
          {(evidence.plan ?? evidence.result?.plan)?.operations.length ? <div className="rail-metrics compact">
            <div className="rail-label">Estimated plan</div>
            <p>{(evidence.plan ?? evidence.result?.plan)?.operations.join(" · ")}</p>
          </div> : null}
        </>}
        {evidence && tab === "evidence" && <>
          {evidence.result && <div className="evidence-section"><div className="rail-label">Query ID</div><code>{evidence.result.id}</code></div>}
          <div className="evidence-section"><div className="rail-label">Approved tables</div>
            <div className="chip-list">{evidence.tables.map((table) => <span className="token-chip" key={table}>{table}</span>)}</div>
          </div>
          {!!evidence.metrics.length && <div className="evidence-section"><div className="rail-label">Metric definitions</div>
            {evidence.metrics.map((metric) => <a className="metric-link" key={metric} href={"/schema?metric=" + metric}>{labelCode(metric)}</a>)}
          </div>}
          <div className="evidence-section"><div className="rail-label">Applied bindings</div>
            <dl className="bindings">{Object.entries(evidence.filters).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl>
          </div>
        </>}
      </div> : <div className="rail-empty"><FileSearch2 size={21} />A completed analysis exposes its SQL and supporting evidence.</div>)}
    </aside>
  );
}
