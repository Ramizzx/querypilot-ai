"use client";

import {
  ArrowDownToLine, ArrowUp, ArrowUpRight, Bookmark, ChartNoAxesCombined, ChevronDown,
  CircleAlert, Database, FileText, Layers3, LoaderCircle, Play, Plus, Search, ShieldCheck, Square, WandSparkles,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, download, followEvents, gallery, modeNames, replayOnly } from "@/lib/api";
import type { Analysis, AnalysisInput, Chart, ChartKind, Gallery, Health, Mode, Pin, Source } from "@/lib/types";
import { ActivityRail, type RailTab } from "./activity";
import { Plot } from "./chart";
import { DataTable, KPICards } from "./results";
import { useActivity } from "./shell";

const initialExamples = [
  { id: "monthly_revenue", question: "Show monthly revenue trends for the past 12 months." },
  { id: "south_decline", question: "Why did revenue decrease in the South region?" },
  { id: "category_decline", question: "Which product categories declined last quarter?" },
  { id: "campaign_roi", question: "Which marketing campaigns delivered the highest return on investment?" },
  { id: "returns_up", question: "Identify products with increasing return rates." },
  { id: "retention", question: "Compare customer retention across acquisition channels." },
  { id: "segment_aov", question: "Which customer segments have the highest average order value?" },
];
const chartKinds = { auto: "Automatic", line: "Line", bar: "Bar", stacked: "Stacked", pie: "Pie", scatter: "Scatter", heatmap: "Heatmap", table: "Table only" };
const exportTypes = [["pdf", "PDF report"], ["csv", "Results CSV"], ["sql", "SQL and bindings"], ["markdown", "Summary Markdown"], ["html", "Interactive chart"]];

function replayMatch(bundle: Gallery | undefined, question: string, current: string | null) {
  const term = question.trim().toLowerCase();
  const exact = bundle?.examples.find((item) => item.question.toLowerCase() === term)?.id;
  if (exact) return exact;
  if (/by region|break this down/.test(term)) return "regional_revenue";
  if (/previous quarter|returning customers/.test(term)) return null;
  if (/turn this|chart|plot/.test(term) && current) return current;
  if (/south.*(?:revenue|declin)|revenue.*south/.test(term)) return "south_decline";
  if (/campaign|roi/.test(term)) return "campaign_roi";
  if (/return rate/.test(term)) return "returns_up";
  if (/retention|churn/.test(term)) return "retention";
  if (/average order value|\baov\b/.test(term)) return "segment_aov";
  if (/category|categories/.test(term)) return "category_decline";
  if (/month.*revenue|revenue.*month/.test(term)) return "monthly_revenue";
  return null;
}

export function Workspace() {
  const params = useSearchParams();
  const requestedRun = params.get("run");
  const dashboardQuestion = params.get("question");
  const activity = useActivity();
  const [bundle, setBundle] = useState<Gallery>();
  const [health, setHealth] = useState<Health>();
  const [run, setRun] = useState<Analysis | null>(null);
  const [preview, setPreview] = useState<string | null>("monthly_revenue");
  const [chartChoice, setChartChoice] = useState<ChartKind>("auto");
  const [text, setText] = useState(dashboardQuestion ?? "");
  const [mode, setMode] = useState<Mode>("quick");
  const [source, setSource] = useState<Source>("demo");
  const [model, setModel] = useState("");
  const [liveToken, setLiveToken] = useState("");
  const [executeSql, setExecuteSql] = useState(false);
  const [tab, setTab] = useState<RailTab>("activity");
  const [chosen, setChosen] = useState("");
  const [notice, setNotice] = useState("");
  const [sending, setSending] = useState(false);
  const [showExamples, setShowExamples] = useState(false);
  const [showExports, setShowExports] = useState(false);
  const stream = useRef<AbortController | null>(null);
  const examplesArea = useRef<HTMLDivElement | null>(null);
  const latest = useRef(0);
  const input = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    gallery().then(setBundle).catch(() => undefined);
    if (!replayOnly) api<Health>("/health").then(setHealth).catch(() => undefined);
    return () => stream.current?.abort();
  }, []);

  useEffect(() => {
    function reset() {
      latest.current += 1;
      stream.current?.abort();
      setPreview(null);
      setChartChoice("auto");
      setRun(null);
      setText("");
      setNotice("");
      setSending(false);
      setChosen("");
      setTab("activity");
      input.current?.focus();
    }
    function examples() {
      setShowExamples(true);
      requestAnimationFrame(() => examplesArea.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    }
    window.addEventListener("querypilot:new", reset);
    window.addEventListener("querypilot:examples", examples);
    return () => {
      window.removeEventListener("querypilot:new", reset);
      window.removeEventListener("querypilot:examples", examples);
    };
  }, []);

  useEffect(() => {
    if (replayOnly || !requestedRun) return;
    const controller = new AbortController();
    let active = true;
    api<Analysis>("/analysis/" + requestedRun, { signal: controller.signal }).then(async (view) => {
      if (!active) return;
      setPreview(null);
      setRun(view);
      setChosen("");
      if (view.status === "running") {
        const end = await followEvents(view.id, view.events.length, (step) => {
          if (active) setRun((item) => item?.id === view.id ? { ...item, events: [...item.events, step] } : item);
        }, controller.signal);
        if (active) setRun(end);
      }
    }).catch((error: unknown) => {
      if (active && !controller.signal.aborted) setNotice(error instanceof Error ? error.message : "Analysis unavailable.");
    });
    return () => { active = false; controller.abort(); };
  }, [requestedRun]);

  const displayed = run ?? (preview ? bundle?.reports[preview] ?? null : null);
  const report = displayed?.report;
  const evidence = report?.evidence.find((item) => item.task === chosen) ?? report?.evidence[0];
  const busy = sending || run?.status === "running";
  const inReplay = !run && !!preview;
  const listing = bundle?.examples ?? initialExamples;
  const chartOptions = chartChoice === "table" && inReplay ? null : report?.chart;

  function liveHeaders() {
    if (!(liveToken || sessionStorage.getItem("querypilot.live"))) return undefined;
    return { "X-QueryPilot-Live": liveToken || sessionStorage.getItem("querypilot.live") || "" };
  }

  async function watch(view: Analysis, stamp: number) {
    const controller = new AbortController();
    stream.current?.abort();
    stream.current = controller;
    setRun(view);
    try {
      const result = await followEvents(view.id, view.events.length, (step) => {
        if (stamp !== latest.current) return;
        setRun((previous) => previous?.id === view.id ? { ...previous, events: [...previous.events, step] } : previous);
      }, controller.signal);
      if (stamp === latest.current) {
        setRun(result);
        window.dispatchEvent(new Event("querypilot:history"));
      }
    } catch (error: unknown) {
      if (!controller.signal.aborted && stamp === latest.current) setNotice(
        error instanceof Error ? error.message : "The event stream was interrupted.",
      );
    }
  }

  async function submit(question: string, chart: ChartKind = "auto", contextual = true) {
    const prompt = question.trim();
    if (prompt.length < 3 || busy) return;
    setNotice("");
    setText("");
    setChosen("");
    setTab("activity");
    if (replayOnly) {
      const key = replayMatch(bundle, prompt, preview);
      if (key && bundle?.reports[key]) {
        setPreview(key);
        setChartChoice(chart);
        setNotice("");
      } else {
        setNotice("This hosted replay contains predefined questions. Choose an example to open its seeded results.");
      }
      return;
    }
    setSending(true);
    const stamp = ++latest.current;
    try {
      const previousId = contextual && run?.status === "completed" ? run.id : undefined;
      const baseline = contextual && !previousId && /^(break this|compare it|show only|turn this)/i.test(prompt)
        ? preview && bundle?.reports[preview]?.question : null;
      const payload: AnalysisInput = {
        question: baseline ? baseline + " " + prompt : prompt,
        mode, source, chart, previous_id: previousId, execute_sql: executeSql,
        ...(source === "live" ? { model: model || health?.models[0]?.id } : {}),
      };
      const view = await api<Analysis>("/analysis", { method: "POST", body: JSON.stringify(payload), headers: liveHeaders() });
      if (stamp === latest.current) {
        setPreview(null);
        await watch(view, stamp);
      }
    } catch (error: unknown) {
      if (stamp === latest.current) {
        setText(prompt);
        setNotice(error instanceof Error ? error.message : "The analysis could not start.");
      }
    } finally {
      if (stamp === latest.current) setSending(false);
    }
  }

  async function resume(decision?: boolean) {
    if (!run || busy || (decision === undefined && text.trim().length < 2)) return;
    setSending(true);
    const stamp = ++latest.current;
    try {
      const body = decision === undefined ? { clarification: text.trim() } : { approve: decision };
      const view = await api<Analysis>("/analysis/" + run.id + "/resume", {
        method: "POST", body: JSON.stringify(body), headers: liveHeaders(),
      });
      setText("");
      await watch(view, stamp);
    } catch (error: unknown) {
      setNotice(error instanceof Error ? error.message : "Resuming this analysis failed.");
    } finally {
      if (stamp === latest.current) setSending(false);
    }
  }

  async function cancel() {
    if (!run) return;
    try {
      setRun(await api<Analysis>("/analysis/" + run.id, { method: "DELETE" }));
      window.dispatchEvent(new Event("querypilot:history"));
    } catch (error: unknown) {
      setNotice(error instanceof Error ? error.message : "The run could not be cancelled.");
    }
  }

  function showSource(queryId: string) {
    const item = report?.evidence.find((entry) => entry.result?.id === queryId);
    if (item) {
      setChosen(item.task);
      setTab("evidence");
      if (!activity) document.querySelector<HTMLButtonElement>(".activity-toggle")?.click();
    }
  }

  async function pin() {
    if (!displayed || !evidence?.result || !report) return;
    try {
      if (inReplay) {
        const stored = JSON.parse(localStorage.getItem("querypilot.pins") || "[]") as Pin[];
        if (stored.length >= 20) throw new Error("This dashboard already contains 20 pins.");
        const item: Pin = {
          id: crypto.randomUUID(), label: evidence.title, analysis_id: displayed.id,
          query_id: evidence.result.id, question: displayed.question, source: "demo", mode: displayed.mode,
          created_at: displayed.created_at, evidence, chart: report.chart?.query_id === evidence.result.id ? report.chart : null,
          kpis: report.kpis.filter((card) => card.reference.query_id === evidence.result?.id),
        };
        localStorage.setItem("querypilot.pins", JSON.stringify([item, ...stored]));
      } else {
        await api<Pin>("/dashboard", { method: "POST", body: JSON.stringify({
          label: evidence.title, query_id: evidence.result.id, analysis_id: displayed.id,
        }) });
      }
      setNotice("Saved to your dashboard.");
    } catch (error: unknown) {
      setNotice(error instanceof Error ? error.message : "The result could not be pinned.");
    }
  }

  async function exportFormat(format: string) {
    if (!displayed || !report) return;
    setShowExports(false);
    if (inReplay && preview) {
      const asset = format === "markdown" ? "md" : format;
      const url = "/replay/exports/" + preview + "." + asset;
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "querypilot-" + preview + "." + asset;
      anchor.click();
      return;
    }
    try {
      const queryId = evidence?.result?.id;
      await download("/analysis/" + displayed.id + "/export/" + format + (
        queryId && ["sql", "csv"].includes(format) ? "?query=" + queryId : ""
      ), "querypilot-" + displayed.id.slice(0, 8) + "." + (format === "markdown" ? "md" : format));
    } catch (error: unknown) {
      setNotice(error instanceof Error ? error.message : "The export is unavailable.");
    }
  }

  function chartChange(kind: ChartKind) {
    if (!displayed) return;
    if (inReplay) {
      setChartChoice(kind);
      return;
    }
    void submit(displayed.question, kind);
  }

  const replayChart: Chart | null | undefined = (() => {
    if (!inReplay || !chartOptions || !["line", "bar"].includes(chartChoice) || chartOptions.kind === chartChoice) return chartOptions;
    const first = chartOptions.data[0];
    if (!("x" in first) || !("y" in first)) return chartOptions;
    return { ...chartOptions, kind: chartChoice, data: chartChoice === "bar" ? [{ type: "bar", x: first.x, y: first.y, marker: { color: "#3177e8" } }] :
      [{ type: "scatter", mode: "lines+markers", x: first.x, y: first.y, line: { color: "#3177e8", width: 3 } }] };
  })();
  const windowLabel = evidence?.filters.start_date && evidence?.filters.end_date ? (
    String(evidence.filters.start_date) + " → " + String(evidence.filters.end_date)
  ) : "";

  return (
    <div className={"analysis-grid" + (activity ? " with-rail" : "")}>
      <main className="analysis-main" id="main">
        <div className="analysis-content">
          <div className="analysis-header">
            <div>
              <div className="section-context"><Database size={13} /> Meridian Supply <span> / </span> {inReplay ? "Seeded example" : displayed?.source === "live" ? "Live model" : modeNames[displayed?.mode ?? mode]}</div>
              <h1>{report?.title ?? (run ? (busy ? "Analyzing your question" : run.question) : "Analysis workspace")}</h1>
              <p>{displayed?.question ?? "Ask a business question about the Meridian Supply dataset."}</p>
            </div>
            {report && <div className="report-actions">
              <button className="icon-button bordered" aria-label="Pin result" title="Pin result" onClick={() => void pin()} disabled={!evidence?.result}><Bookmark size={16} /></button>
              <div className="download-menu">
                <button className="secondary-button small-button" aria-expanded={showExports} onClick={() => setShowExports(!showExports)}><ArrowDownToLine size={15} /><span>Export</span><ChevronDown size={13} /></button>
                {showExports && <div className="dropdown">{exportTypes.map(([id, title]) => <button key={id} onClick={() => void exportFormat(id)}
                  disabled={(id === "csv" && !evidence?.result) || (id === "html" && !report.chart)}>{title}</button>)}</div>}
              </div>
            </div>}
          </div>
          {notice && <div className="notice" role="status">{notice}</div>}
          {run?.error && <div className="warning-panel" role="alert"><CircleAlert size={17} />{run.error}</div>}
          {run?.pending && <div className="pending-panel">
            <ShieldCheck size={19} /><div><strong>{run.pending.kind === "approval" ? "Query approval required" : "A detail is needed"}</strong>
              <p>{run.pending.message}</p>
              {run.pending.sql && <pre className="rail-sql"><code>{run.pending.sql}</code></pre>}
              {run.pending.kind === "approval" && <div className="button-row"><button className="primary-button" onClick={() => void resume(true)}>Approve read</button>
                <button className="secondary-button" onClick={() => void resume(false)}>Decline</button></div>}
            </div>
          </div>}
          {report ? <>
            <KPICards cards={report.kpis} onSelect={showSource} />
            {report.chart && <section className="surface chart-card">
              <div className="surface-heading"><div><h2><ChartNoAxesCombined size={17} /> {report.chart.title}</h2>{windowLabel && <small>{windowLabel}</small>}</div>
                <div className="select-wrap compact-select"><select aria-label="Chart type" value={inReplay ? chartChoice : report.chart.kind} onChange={(event) => chartChange(event.target.value as ChartKind)}>
                  {Object.entries(chartKinds).filter(([key]) => !inReplay || ["auto", "bar", "line", "table"].includes(key))
                    .map(([key, value]) => <option key={key} value={key}>{value}{key === "line" || key === "bar" ? " chart" : ""}</option>)}
                </select><ChevronDown size={13} /></div>
              </div>
              {replayChart ? <Plot chart={replayChart} /> : evidence?.result && <DataTable result={evidence.result} />}
            </section>}
            <section className="surface summary-card">
              <div className="summary-icon"><FileText size={18} /></div><div><h2>Executive summary</h2><p>{report.summary}</p>
                {report.findings.length > 1 && <ul className="finding-list">{report.findings.slice(1).map((finding, index) => (
                  <li key={index}>{finding.text} {finding.references[0] && <button onClick={() => showSource(finding.references[0].query_id)}>Evidence <ArrowUpRight size={12} /></button>}</li>
                ))}</ul>}
                {report.findings[0]?.references[0] && <button className="quiet-link" onClick={() => showSource(report.findings[0].references[0].query_id)}>View supporting evidence <ArrowUpRight size={13} /></button>}
              </div>
            </section>
            {evidence && <section className="surface table-card">
              <div className="surface-heading"><div><h2>Query results</h2><small>{evidence.result ? evidence.result.row_count + " rows returned" : "SQL preview"}</small></div>
                {report.evidence.length > 1 && <div className="select-wrap compact-select"><select aria-label="Result query" value={evidence.task} onChange={(event) => setChosen(event.target.value)}>
                  {report.evidence.map((item) => <option key={item.task} value={item.task}>{item.title}</option>)}
                </select><ChevronDown size={13} /></div>}
              </div>
              {evidence.result ? <DataTable result={evidence.result} /> : <pre className="rail-sql"><code>{evidence.sql}</code></pre>}
              {inReplay && !replayOnly && <div className="table-note">View from a recorded run. <button className="quiet-link" onClick={() => void submit(displayed?.question ?? "", "auto", false)}>Run against PostgreSQL <Play size={12} /></button></div>}
            </section>}
            <details className="surface details-card"><summary><ShieldCheck size={16} />Verification, assumptions and limitations</summary>
              {report.checks.map((check, index) => <p key={index}><strong>{check.name}</strong> · {check.detail}</p>)}
              {[...report.assumptions, ...report.limitations].map((line, index) => <p key={index}>{line}</p>)}
              {displayed?.source === "live" && <p>Provider tokens {report.usage.input_tokens ?? "unreported"} in / {report.usage.output_tokens ?? "unreported"} out · Estimated cost {report.usage.estimated_usd === null ? "unavailable" : "$" + report.usage.estimated_usd.toFixed(4)}</p>}
            </details>
          </> : !busy && !run?.pending && <section className="surface empty-analysis">
            <div className="empty-analysis-icon"><Search size={25} /></div><h2>Start with a business question</h2>
            <p>Explore revenue, campaign performance, returns, inventory, and customer retention.</p>
            <button className="secondary-button" onClick={() => setShowExamples(!showExamples)}><Plus size={15} /> Example questions</button>
          </section>}
          {busy && !report && <div className="surface loading-card" role="status"><LoaderCircle size={20} className="spin" />Working through the analysis…</div>}
          <div id="examples" ref={examplesArea} className="examples-area">
            <button className="example-heading" aria-expanded={showExamples} onClick={() => setShowExamples(!showExamples)}><WandSparkles size={15} /> Example questions <ChevronDown size={15} /></button>
            {showExamples && <div className="example-grid">{listing.map((item) => <button key={item.id} onClick={() => void submit(item.question, "auto", false)} disabled={busy}>{item.question}<ArrowUpRight size={13} /></button>)}</div>}
          </div>
        </div>
        <div className="composer-zone">
          {report && (
            <div className="suggestion-row">
              {report.suggestions.filter((item) => !replayOnly || !/previous|returning/i.test(item)).slice(0, 3)
                .map((item) => <button key={item} onClick={() => void submit(item, item.includes("bar chart") ? "bar" : "auto")} disabled={busy}>{item}</button>)}
            </div>
          )}
          <form className="composer" onSubmit={(event) => {
            event.preventDefault();
            if (run?.status === "clarification") void resume();
            else void submit(text);
          }}>
            <textarea ref={input} aria-label="Business question" value={text} onChange={(event) => setText(event.target.value)}
              placeholder={run?.status === "clarification" ? "Add a clarification…" : "Ask a business question…"} maxLength={1500}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.closest("form")?.requestSubmit(); }
              }} />
            <div className="composer-actions">
              <div className="composer-controls">
                {!replayOnly && <div className="select-wrap composer-select"><Layers3 size={14} /><select aria-label="Analysis mode" value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
                  {Object.entries(modeNames).map(([value, title]) => <option value={value} key={value}>{title}</option>)}
                </select><ChevronDown size={12} /></div>}
                <div className="select-wrap composer-select"><span className="status-dot" /><select aria-label="Analysis source" value={source} onChange={(event) => {
                  setSource(event.target.value as Source);
                }}>
                  <option value="demo">{replayOnly ? "Recorded demo" : "Seeded demo"}</option>
                  {!!health?.models.length && <option value="live">Live model</option>}
                </select>{!!health?.models.length && <ChevronDown size={12} />}</div>
                {source === "live" && health?.models.length ? <div className="select-wrap composer-select">
                  <select aria-label="Live model" value={model || health.models[0].id} onChange={(event) => setModel(event.target.value)}>
                    {health.models.map((item) => <option key={item.id} value={item.id}>{item.model}</option>)}
                  </select><ChevronDown size={12} /></div> : null}
                {mode === "sql" && !replayOnly && <label className="execute-choice"><input type="checkbox" checked={executeSql} onChange={(event) => setExecuteSql(event.target.checked)} /> Execute after validation</label>}
              </div>
              {busy && run ? <button type="button" className="send-button stop-button" onClick={() => void cancel()} title="Cancel analysis" aria-label="Cancel analysis"><Square size={14} /></button> :
                <button type="submit" className="send-button" disabled={text.trim().length < 2 || busy || run?.status === "approval"} title="Run analysis" aria-label="Run analysis"><ArrowUp size={19} /></button>}
            </div>
            {source === "live" && health?.live_requires_token && <input className="live-token" type="password" aria-label="Live access token" placeholder="Live access token"
              value={liveToken} onChange={(event) => { setLiveToken(event.target.value); sessionStorage.setItem("querypilot.live", event.target.value); }} />}
          </form>
          <div className="composer-foot"><ShieldCheck size={12} />{replayOnly ? "Reports recorded from seeded PostgreSQL results." : "Read-only database access · SQL is validated before execution."}
            {mode === "sql" && !replayOnly && <Link href="/sql">Open SQL playground <ArrowUpRight size={11} /></Link>}
          </div>
        </div>
      </main>
      {activity && <ActivityRail analysis={displayed} evidence={evidence} setEvidence={setChosen} tab={tab} setTab={setTab} preview={inReplay} />}
    </div>
  );
}
