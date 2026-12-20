"use client";

import {
  ArrowUpRight, BarChart3, Database, FlaskConical, History, Layers3, Menu, PanelRightClose,
  PanelRightOpen, Plus, Settings2, Table2, TerminalSquare, Workflow, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useState } from "react";
import { api, githubUrl, replayOnly } from "@/lib/api";
import type { Analysis, Health } from "@/lib/types";
import { Brand } from "./brand";

const links = [
  { href: "/workspace", label: "Analysis workspace", icon: Layers3 },
  { href: "/sql", label: "SQL playground", icon: TerminalSquare },
  { href: "/schema", label: "Database explorer", icon: Workflow },
  { href: "/dashboards", label: "Saved dashboards", icon: BarChart3 },
  { href: "/evaluations", label: "Evaluations", icon: FlaskConical },
];

const ShellSettings = createContext({ activity: true });

export function useActivity() {
  return useContext(ShellSettings).activity;
}

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [activity, setActivity] = useState(true);
  const [menu, setMenu] = useState(false);
  const [settings, setSettings] = useState(false);
  const [history, setHistory] = useState<Analysis[]>([]);
  const [health, setHealth] = useState<Health>();
  useEffect(() => {
    if (replayOnly) return;
    function refresh() {
      api<Analysis[]>("/analysis").then(setHistory).catch(() => undefined);
    }
    refresh();
    api<Health>("/health").then(setHealth).catch(() => undefined);
    window.addEventListener("querypilot:history", refresh);
    return () => window.removeEventListener("querypilot:history", refresh);
  }, []);
  const active = links.find(({ href }) => href === path);
  const historyTitle = (item: Analysis) => item.question.replace(/[?!.]$/, "");
  return (
    <ShellSettings.Provider value={{ activity }}>
      <div className="app-shell">
        {menu && <button className="mobile-shade" aria-label="Close navigation" onClick={() => setMenu(false)} />}
        <aside className={"sidebar" + (menu ? " is-open" : "")}>
          <div className="sidebar-top">
            <Brand dark />
            <button className="icon-button mobile-close" aria-label="Close navigation" onClick={() => setMenu(false)}><X size={18} /></button>
          </div>
          <Link href="/workspace" className="primary-button side-new" onClick={() => {
            window.dispatchEvent(new Event("querypilot:new"));
            setMenu(false);
          }}><Plus size={17} /><span>New analysis</span></Link>
          <div className="side-group">
            <div className="side-caption">Workspace</div>
            <nav aria-label="Workspace">
              {links.map(({ href, label, icon: Icon }) => (
                <Link key={href} href={href} className={"nav-link" + (path === href ? " active" : "")}
                  aria-current={path === href ? "page" : undefined} onClick={() => setMenu(false)}>
                  <Icon size={16} strokeWidth={1.75} />{label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="side-group side-recent">
            <div className="side-caption">Recent analyses</div>
            {history.length ? history.slice(0, 5).map((item) => (
              <Link key={item.id} href={"/workspace?run=" + item.id} className="nav-link recent-link" title={item.question}
                onClick={() => setMenu(false)}><History size={14} /><span>{historyTitle(item)}</span></Link>
            )) : <span className="side-empty">Your analyses appear here.</span>}
            <Link href="/workspace#examples" className="nav-link examples-link" onClick={() => {
              window.dispatchEvent(new Event("querypilot:examples"));
              setMenu(false);
            }}><Table2 size={15} />Example questions</Link>
          </div>
          <div className="side-bottom">
            <button className="nav-link" onClick={() => setSettings(true)}><Settings2 size={16} />Settings</button>
            <a className="nav-link" href={githubUrl} target="_blank" rel="noreferrer"><ArrowUpRight size={16} />GitHub repository</a>
            <div className="database-chip">
              <span className="database-icon"><Database size={16} /></span>
              <span><strong>Meridian Supply</strong><small>Synthetic retail dataset</small></span>
              <span className={"status-dot " + (health?.status === "degraded" ? "warning-dot" : "")} title={replayOnly ? "Seeded replay" : health?.status === "ready" ? "Database ready" : "Synthetic dataset"} />
            </div>
          </div>
        </aside>
        <div className="shell-body">
          <header className="workspace-top">
            <div className="breadcrumbs">
              <button className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setMenu(true)}><Menu size={20} /></button>
              <span>Workspace</span><span className="slash">/</span><strong>{active?.label ?? "QueryPilot AI"}</strong>
            </div>
            <div className="top-actions">
              <span className="connection-pill"><span className="status-dot" />{replayOnly ? "Demo replay" : "Seeded demo"}</span>
              {path === "/workspace" && <button className="icon-button activity-toggle" aria-label={activity ? "Collapse agent activity" : "Open agent activity"} onClick={() => setActivity(!activity)}>
                {activity ? <PanelRightClose size={18} /> : <PanelRightOpen size={18} />}
              </button>}
            </div>
          </header>
          {children}
        </div>
      </div>
      {settings && <div className="modal-backdrop" onClick={() => setSettings(false)}>
        <section className="ui-dialog" role="dialog" aria-modal="true" aria-labelledby="settings-title" onClick={(event) => event.stopPropagation()}>
          <div className="dialog-title"><h2 id="settings-title">Workspace settings</h2><button className="icon-button" onClick={() => setSettings(false)} aria-label="Close settings"><X size={18} /></button></div>
          <dl className="settings-list">
            <div><dt>Dataset</dt><dd>{health?.dataset ?? "meridian-retail-v1"}</dd></div>
            <div><dt>Reporting date</dt><dd>{health?.reference_date ?? "2026-01-01"}</dd></div>
            <div><dt>Database</dt><dd>{health?.dialect === "snowflake" ? "Snowflake" : "PostgreSQL"}</dd></div>
            <div><dt>Live models configured</dt><dd>{health?.models.length ?? 0}</dd></div>
          </dl>
          <button className="secondary-button" onClick={() => {
            localStorage.removeItem("querypilot.session");
            localStorage.removeItem("querypilot.pins");
            sessionStorage.removeItem("querypilot.live");
            window.history.replaceState(null, "", "/workspace");
            window.location.reload();
          }}>Start a private browser session</button>
        </section>
      </div>}
    </ShellSettings.Provider>
  );
}
