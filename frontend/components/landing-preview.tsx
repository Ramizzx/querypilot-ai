"use client";

import { Activity, ArrowUpRight, Check, ChevronDown, Database, PanelLeft } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { gallery, numberText } from "@/lib/api";
import type { Gallery } from "@/lib/types";
import { Plot } from "./chart";

const tabs = [
  { key: "monthly_revenue", text: "Revenue" },
  { key: "south_decline", text: "Regional drivers" },
  { key: "retention", text: "Retention" },
];

export function LandingPreview() {
  const [selected, setSelected] = useState(tabs[0].key);
  const [bundle, setBundle] = useState<Gallery>();
  useEffect(() => { gallery().then(setBundle).catch(() => undefined); }, []);
  const report = bundle?.reports[selected]?.report;
  return <div className="landing-preview" aria-label="Interactive seeded product preview">
    <div className="preview-top"><PanelLeft size={15} /><span>Analysis workspace</span><span className="connection-pill"><span className="status-dot" /> Seeded results</span></div>
    <div className="preview-body">
      <div className="preview-context"><Database size={13} /> Meridian Supply <ChevronDown size={13} /></div>
      <div className="preview-title"><h2>{report?.title ?? "Monthly revenue trends"}</h2><Link aria-label="Open analysis workspace" href="/workspace"><ArrowUpRight size={17} /></Link></div>
      <div className="preview-tabs" aria-label="Preview an analysis">{tabs.map((item) => <button className={selected === item.key ? "active" : ""}
        key={item.key} onClick={() => setSelected(item.key)}>{item.text}</button>)}</div>
      <div className="preview-kpis">{report?.kpis.slice(0, 3).map((card) => <div key={card.label}><span>{card.label}</span>
        <strong>{typeof card.value === "number" ? numberText(card.value, card.format) : card.value}</strong></div>)}</div>
      {report?.chart && <Plot chart={report.chart} height={218} />}
    </div>
    <div className="preview-foot"><Activity size={15} /> Agent activity <span><Check size={13} /> SQL validated</span></div>
  </div>;
}
