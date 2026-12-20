"use client";

import { Database, GitBranch, KeyRound, Network, Table2 } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, gallery, labelCode, replayOnly } from "@/lib/api";
import type { Metric, Schema } from "@/lib/types";

const positions: Record<string, [number, number]> = {
  categories: [19, 20], products: [210, 20], inventory: [409, 20], regions: [609, 20],
  returns: [19, 133], order_items: [210, 133], orders: [409, 133], customers: [609, 133],
  payments: [19, 246], sales_facts: [210, 246], marketing_campaigns: [409, 246], web_sessions: [609, 246],
};

export function Explorer() {
  const requestedMetric = useSearchParams().get("metric");
  const [schema, setSchema] = useState<Schema>();
  const [metrics, setMetrics] = useState<Record<string, Metric>>({});
  const [selected, setSelected] = useState("orders");
  const [tab, setTab] = useState<"schema" | "metrics">(requestedMetric ? "metrics" : "schema");
  const [metric, setMetric] = useState(requestedMetric ?? "net_revenue");
  const canvas = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (replayOnly) {
      gallery().then((bundle) => { setSchema(bundle.schema); setMetrics(bundle.metrics); }).catch(() => undefined);
    } else {
      Promise.all([api<Schema>("/schema"), api<Record<string, Metric>>("/metrics")]).then(([db, catalog]) => {
        setSchema(db); setMetrics(catalog);
      }).catch(() => gallery().then((bundle) => { setSchema(bundle.schema); setMetrics(bundle.metrics); }).catch(() => undefined));
    }
  }, []);

  useEffect(() => {
    const draw = canvas.current?.getContext("2d");
    if (!draw || !schema || tab !== "schema") return;
    draw.clearRect(0, 0, 780, 340);
    for (const relation of schema.relationships) {
      const [from] = relation.source.split(".");
      const [to] = relation.target.split(".");
      const a = positions[from];
      const b = positions[to];
      if (!a || !b) continue;
      const active = from === selected || to === selected;
      draw.strokeStyle = active ? "#387df0" : "#c9d3e0";
      draw.lineWidth = active ? 2 : 1;
      draw.setLineDash(relation.physical ? [] : [4, 4]);
      draw.beginPath();
      const side = b[0] >= a[0];
      const x1 = a[0] + (side ? 152 : 0);
      const x2 = b[0] + (side ? 0 : 152);
      const y1 = a[1] + 30;
      const y2 = b[1] + 30;
      if (a[0] === b[0]) {
        const outer = a[0] + 168;
        draw.moveTo(a[0] + 152, y1);
        draw.bezierCurveTo(outer, y1, outer, y2, a[0] + 152, y2);
      } else {
        draw.moveTo(x1, y1);
        const mid = (x1 + x2) / 2;
        draw.bezierCurveTo(mid, y1, mid, y2, x2, y2);
      }
      draw.stroke();
    }
  }, [schema, selected, tab]);

  const table = schema?.tables[selected];
  const relations = schema?.relationships.filter((item) => item.source.startsWith(selected + ".") || item.target.startsWith(selected + "."));
  const definition = metrics[metric];
  return <main className="page-content" id="main">
    <div className="section-context"><Database size={15} /> Meridian Supply</div>
    <h1>Database explorer</h1><p className="page-description">Explore approved tables, column definitions, join relationships, and business metrics.</p>
    <div className="page-tabs"><button className={tab === "schema" ? "active" : ""} onClick={() => setTab("schema")}><Network size={15} /> Schema graph</button>
      <button className={tab === "metrics" ? "active" : ""} onClick={() => setTab("metrics")}><Table2 size={15} /> Metric definitions</button></div>
    {tab === "schema" && <div className="explorer-grid">
      <section className="surface graph-panel">
        <div className="surface-heading"><h2><GitBranch size={16}/> Entity relationships</h2><span className="token-chip">{Object.keys(schema?.tables ?? {}).length} approved sources</span></div>
        <div className="graph-scroll">
          <div className="schema-diagram"><canvas ref={canvas} width="780" height="340" aria-hidden="true" />
            {Object.entries(schema?.tables ?? {}).map(([name, item]) => {
              const position = positions[name];
              return position && <button className={"schema-node" + (selected === name ? " selected" : "")}
                style={{ left: position[0], top: position[1] }} key={name} onClick={() => setSelected(name)}>
                <Table2 size={14} /><span><strong>{name}</strong><small>{Object.keys(item.columns).length} columns · {item.kind}</small></span>
              </button>;
            })}
          </div>
        </div>
        <p className="padded muted">Solid lines show foreign keys. Dashed lines link the sales view to its underlying entities.</p>
      </section>
      <section className="surface schema-details">
        <div className="surface-heading"><h2>{selected}</h2></div>
        {table && <><p>{table.description}</p><dl>
          {Object.entries(table.columns).map(([name, type]) => <div key={name}><dt>{name === table.key && <KeyRound size={12} />}{name}</dt><dd>{type}</dd></div>)}
        </dl><h3>Relationships</h3><ul>{relations?.map((relation) => <li key={relation.source + relation.target}>{relation.source} → {relation.target}</li>)}</ul></>}
      </section>
    </div>}
    {tab === "metrics" && <div className="explorer-grid metrics-grid">
      <section className="surface metric-list">{Object.entries(metrics).map(([key, item]) => <button key={key} onClick={() => setMetric(key)} className={key === metric ? "active" : ""}>{item.name}</button>)}</section>
      {definition && <section className="surface metric-definition"><div className="surface-heading"><h2>{definition.name}</h2></div><div className="padded">
        <p>{definition.description}</p><pre className="rail-sql"><code>{definition.calculation}</code></pre>
        <dl className="settings-list"><div><dt>Grain</dt><dd>{definition.grain}</dd></div><div><dt>Date field</dt><dd>{definition.date_field}</dd></div>
          <div><dt>Approved sources</dt><dd>{definition.tables.join(", ")}</dd></div></dl>
        <h3>Dimensions</h3><div className="chip-list">{definition.dimensions.map((item) => <span className="token-chip" key={item}>{labelCode(item)}</span>)}</div>
        <h3>Business rules</h3><ul>{definition.rules.map((rule) => <li key={rule}>{rule}</li>)}</ul>
      </div></section>}
    </div>}
  </main>;
}
