"use client";

import { PostgreSQL, sql } from "@codemirror/lang-sql";
import { Braces, Check, ChevronRight, Clock3, Code2, FileSearch, ListTree, Play, ShieldCheck } from "lucide-react";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { api, numberText, replayOnly } from "@/lib/api";
import type { Scalar, SqlHistory, SqlOutput, SqlValidation } from "@/lib/types";
import { DataTable } from "./results";

const Editor = dynamic(() => import("@uiw/react-codemirror"), { ssr: false });
const extension = sql({ dialect: PostgreSQL });
const starter = [
  "SELECT",
  "  region_name,",
  "  ROUND(SUM(net_usd), 2) AS net_revenue,",
  "  COUNT(DISTINCT order_id) AS completed_orders",
  "FROM analytics.sales_facts",
  "WHERE order_date >= CAST(:start_date AS DATE)",
  "  AND order_date < CAST(:end_date AS DATE)",
  "GROUP BY region_name",
  "ORDER BY net_revenue DESC",
].join("\n");
const bindings = JSON.stringify({ start_date: "2025-10-01", end_date: "2026-01-01" }, null, 2);

export function Playground() {
  const [source, setSource] = useState(starter);
  const [params, setParams] = useState(bindings);
  const [history, setHistory] = useState<SqlHistory[]>([]);
  const [validated, setValidated] = useState<SqlValidation>();
  const [output, setOutput] = useState<SqlOutput>();
  const [showPlan, setShowPlan] = useState(false);
  const [locked, setLocked] = useState(replayOnly);
  const [working, setWorking] = useState(false);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (replayOnly) return;
    api<{ sql_enabled: boolean }>("/health").then((health) => setLocked(!health.sql_enabled)).catch(() => undefined);
    api<SqlHistory[]>("/sql/history").then(setHistory).catch(() => undefined);
  }, []);

  function reset() {
    setValidated(undefined);
    setNotice("");
    setShowPlan(false);
  }

  async function operate(action: "validate" | "explain" | "format" | "execute") {
    if (locked || working) return;
    setWorking(true);
    setNotice("");
    try {
      const parsed: unknown = JSON.parse(params || "{}");
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed) ||
          Object.values(parsed).some((value) => value !== null && typeof value === "object")) {
        throw new Error("Bindings must be a JSON object containing scalar values.");
      }
      const body = { sql: source, params: parsed as Record<string, Scalar> };
      if (action === "execute") {
        const result = await api<SqlOutput>("/sql/execute", {
          method: "POST", body: JSON.stringify({ ...body, approval_id: validated?.approval_id ?? undefined }),
        });
        setValidated(result.validation);
        setOutput(result);
        void api<SqlHistory[]>("/sql/history").then(setHistory);
      } else {
        const result = await api<SqlValidation>("/sql/validate", { method: "POST", body: JSON.stringify(body) });
        if (action === "format" && result.formatted && result.accepted) {
          setSource(result.formatted);
          setParams(JSON.stringify(result.params, null, 2));
          setValidated({ ...result, approval_id: null });
        } else {
          setValidated(result);
        }
        if (action === "explain") setShowPlan(true);
      }
    } catch (error: unknown) {
      setNotice(error instanceof SyntaxError ? "Bindings are not valid JSON." : error instanceof Error ? error.message : "SQL request failed.");
    } finally {
      setWorking(false);
    }
  }

  return <main className="page-content" id="main">
    <div className="section-context"><Code2 size={15} /> Query tools</div>
    <h1>SQL playground</h1>
    <p className="page-description">Inspect query plans and execute validated, read-only SQL over the approved catalog.</p>
    {locked && <div className="notice"><ShieldCheck size={16} /> This deployment provides a read-only preview. Open a local instance to execute SQL.</div>}
    <div className="playground-grid">
      <section className="surface editor-card">
        <div className="surface-heading"><h2><Code2 size={16} /> Query editor</h2><span className="token-chip">PostgreSQL</span></div>
        <div className="code-editor"><Editor value={source} minHeight="255px" extensions={[extension]} onChange={(value) => { setSource(value); reset(); }}
          editable={!locked && !working} aria-label="SQL editor" basicSetup={{ lineNumbers: true, foldGutter: false, highlightActiveLineGutter: false }} /></div>
        <label className="editor-bindings"><span><Braces size={15} /> Named bindings</span>
          <textarea aria-label="Named bindings" rows={3} value={params} onChange={(event) => { setParams(event.target.value); reset(); }} readOnly={locked || working} /></label>
        <div className="editor-actions">
          <button className="secondary-button" disabled={locked || working} onClick={() => void operate("format")}><Braces size={15} /> Format SQL</button>
          <button className="secondary-button" disabled={locked || working} onClick={() => void operate("explain")}><FileSearch size={15} /> Explain SQL</button>
          <button className="secondary-button" disabled={locked || working} onClick={() => void operate("validate")}><ShieldCheck size={15} /> Validate query</button>
          <button className="primary-button" disabled={locked || working || !validated?.accepted || (validated?.requires_approval && !validated.approval_id)}
            onClick={() => void operate("execute")}><Play size={14} /> {validated?.requires_approval ? "Approve and execute" : "Execute validated query"}</button>
        </div>
      </section>
      <aside className="surface sql-history">
        <div className="surface-heading"><h2><Clock3 size={16} /> Query history</h2></div>
        {history.length ? history.map((item) => <button className="history-card" key={item.id} onClick={() => {
          setSource(item.sql); setParams(JSON.stringify(item.params, null, 2)); reset();
        }}>
          <span><code>{item.sql.replace(/\s+/g, " ")}</code><small>{item.row_count} rows · {numberText(item.duration_ms)} ms</small></span><ChevronRight size={14} />
        </button>) : <p className="muted padded">Executed queries appear here.</p>}
      </aside>
    </div>
    {notice && <div role="alert" className="warning-panel">{notice}</div>}
    {validated && <div className={validated.accepted ? "notice" : "warning-panel"} role="status">
      {validated.accepted && <Check size={16} />}{validated.message}{validated.requires_approval && " This plan requires explicit approval."}
    </div>}
    {showPlan && validated?.accepted && <section className="surface table-card">
      <div className="surface-heading"><h2><ListTree size={17} /> SQL explanation</h2><span className="token-chip">Estimated plan</span></div>
      <p className="padded">{validated.explanation}</p>
      {validated.plan?.cost !== null && validated.plan?.cost !== undefined && <p className="padded">Estimated cost {numberText(validated.plan.cost)} · Estimated rows {numberText(validated.plan.estimated_rows ?? 0)}</p>}
      {validated.plan?.nodes?.length ? <div className="data-table-wrap"><table className="data-table">
        <thead><tr><th>Operation</th><th>Estimated rows</th><th>Estimated cost</th></tr></thead>
        <tbody>{validated.plan.nodes.map((node, index) => <tr key={index}><td style={{ paddingLeft: 13 + Math.min(node.depth, 7) * 16 }}>{node.name}</td>
          <td>{node.estimated_rows ?? "—"}</td><td>{node.cost === null ? "—" : numberText(node.cost)}</td></tr>)}</tbody>
      </table></div> : null}
    </section>}
    {output && <section className="surface table-card"><div className="surface-heading"><h2>Query results</h2>
      <span className="token-chip">{output.result.row_count} rows · {numberText(output.result.duration_ms)} ms</span></div><DataTable result={output.result} /></section>}
  </main>;
}
