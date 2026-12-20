"use client";

import { ArrowUpRight, Bookmark, CalendarDays, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, followEvents, replayOnly } from "@/lib/api";
import type { Analysis, Pin, Report } from "@/lib/types";
import { Plot } from "./chart";
import { DataTable, KPICards } from "./results";

function localPins() {
  try { return JSON.parse(localStorage.getItem("querypilot.pins") || "[]") as Pin[]; }
  catch { return []; }
}

export function Dashboard() {
  const [pins, setPins] = useState<Pin[]>([]);
  const [local, setLocal] = useState<string[]>([]);
  const [selected, setSelected] = useState("");
  const [notice, setNotice] = useState("");
  const [filtered, setFiltered] = useState<Report>();
  const [busy, setBusy] = useState(false);
  const [region, setRegion] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  useEffect(() => {
    const saved = localPins();
    const load = replayOnly ? Promise.resolve([]) : api<Pin[]>("/dashboard").catch(() => []);
    load.then((remote) => {
      setLocal(saved.map((item) => item.id));
      setPins([...remote, ...saved]);
    });
  }, []);
  const item = pins.find((pin) => pin.id === selected) ?? pins[0];

  async function remove(pin: Pin) {
    try {
      if (local.includes(pin.id)) {
        localStorage.setItem("querypilot.pins", JSON.stringify(localPins().filter((entry) => entry.id !== pin.id)));
      } else await api<void>("/dashboard/" + pin.id, { method: "DELETE" });
      setPins(pins.filter((entry) => entry.id !== pin.id));
      setFiltered(undefined);
    } catch (error: unknown) { setNotice(error instanceof Error ? error.message : "This pin could not be removed."); }
  }

  async function apply() {
    if (!item || replayOnly || item.source === "live" || busy) return;
    if ((!!start !== !!end) || (start && end && end <= start)) {
      setNotice("Select a start and end date with the end after the start.");
      return;
    }
    setNotice("");
    setBusy(true);
    try {
      const run = await api<Analysis>("/analysis", { method: "POST", body: JSON.stringify({
        question: item.filter_question ?? item.question, source: item.source, mode: item.mode, execute_sql: true,
        previous_id: !item.filter_question && !local.includes(item.id) ? item.analysis_id : undefined,
        filters: start && end ? { start, end, region: region || undefined } : { region: region || undefined },
      }) });
      const view = await followEvents(run.id, 0, () => undefined, new AbortController().signal);
      if (!view.report) throw new Error(view.pending?.message ?? view.error ?? "This filter did not return a report.");
      setFiltered(view.report);
      window.dispatchEvent(new Event("querypilot:history"));
    } catch (error: unknown) { setNotice(error instanceof Error ? error.message : "This filter could not be applied."); }
    finally { setBusy(false); }
  }

  const result = filtered?.evidence.find((entry) => entry.task === item?.evidence.task)?.result ??
    (filtered ? filtered.evidence[0]?.result : item?.evidence.result);
  const chart = filtered ? filtered.chart : item?.chart;
  return <main className="page-content" id="main">
    <div className="section-context"><Bookmark size={15} /> My workspace</div>
    <h1>Saved dashboards</h1><p className="page-description">Keep the charts, KPI cards, and tables you want to revisit.</p>
    {notice && <div className="notice" role="status">{notice}</div>}
    {!item ? <section className="surface empty-analysis"><div className="empty-analysis-icon"><Bookmark size={25} /></div>
      <h2>No pinned results yet</h2><p>Pin a result from an analysis to start your dashboard.</p><Link href="/workspace" className="primary-button">Open analysis workspace <ArrowUpRight size={14} /></Link>
    </section> : <div className="dashboard-grid">
      <nav className="surface metric-list" aria-label="Pinned results">{pins.map((pin) => <button key={pin.id}
        className={pin.id === item.id ? "active" : ""} onClick={() => { setSelected(pin.id); setFiltered(undefined); setNotice(""); }}>{pin.label}</button>)}</nav>
      <div className="dashboard-detail">
        <section className="surface chart-card">
          <div className="surface-heading"><div><h2>{item.label}</h2><small>{item.question}</small></div>
            <button className="icon-button bordered" aria-label="Remove pin" onClick={() => void remove(item)}><Trash2 size={15} /></button></div>
          {item.source === "demo" && !replayOnly && <form className="dashboard-filters" onSubmit={(event) => { event.preventDefault(); void apply(); }}>
            <CalendarDays size={16} /><label>Start <input aria-label="Start date" type="date" value={start} onChange={(event) => setStart(event.target.value)} /></label>
            <label>End (exclusive) <input aria-label="End date" type="date" value={end} onChange={(event) => setEnd(event.target.value)} /></label>
            <label>Region <select aria-label="Region" value={region} onChange={(event) => setRegion(event.target.value)}><option value="">All regions</option>
              {["North", "South", "Europe", "Asia Pacific", "West"].map((name) => <option key={name}>{name}</option>)}</select></label>
            <button className="secondary-button" disabled={busy}>{busy ? "Running…" : "Apply filters"}</button>
          </form>}
          {(replayOnly || item.source === "live") && <p className="padded muted">Saved results retain the original reporting filters.</p>}
          <div className="padded"><KPICards cards={filtered?.kpis ?? item.kpis} /></div>
          {chart && <Plot chart={chart} />}
          {result && <DataTable result={result} />}
        </section>
      </div>
    </div>}
  </main>;
}
