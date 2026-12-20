import Link from "next/link";
import { ArrowRight, ArrowUpRight, Database, FileCheck2, GitBranch, Layers3, ShieldCheck, Workflow } from "lucide-react";
import { Brand } from "@/components/brand";
import { LandingPreview } from "@/components/landing-preview";
import { githubUrl } from "@/lib/api";

const capabilities = [
  { title: "Investigate changes", icon: Workflow, copy: "Follow an analysis from intent and schema selection to bounded follow-up queries." },
  { title: "Review every number", icon: FileCheck2, copy: "Trace findings to the executed SQL, source tables, filters, and metric definitions." },
  { title: "Query with safeguards", icon: ShieldCheck, copy: "Deterministic validation, scoped database grants, and execution budgets protect every read." },
];

export default function Home() {
  return <div className="landing">
    <header className="landing-nav"><Brand dark />
      <nav aria-label="Product"><a href="#architecture">Architecture</a><a href={githubUrl} target="_blank" rel="noreferrer">GitHub <ArrowUpRight size={13} /></a>
        <Link href="/workspace" className="secondary-button">Launch demo <ArrowRight size={15} /></Link></nav>
    </header>
    <main id="main">
      <section className="landing-hero"><div className="hero-copy">
        <div className="hero-kicker"><span className="status-dot" /> Evidence-backed SQL analysis</div>
        <h1>From business questions to <span>verified answers.</span></h1>
        <p>Investigate your data with an AI analyst that validates every query and shows the evidence behind its conclusions.</p>
        <div className="hero-buttons"><Link href="/workspace" className="primary-button">Launch demo <ArrowRight size={17} /></Link>
          <a href={githubUrl} className="secondary-button" target="_blank" rel="noreferrer"><GitBranch size={16} /> View on GitHub</a></div>
        <div className="hero-note"><Database size={14} /> Synthetic PostgreSQL dataset. No account required for the demo.</div>
      </div><LandingPreview /></section>
      <section className="landing-capabilities" aria-label="Core capabilities">
        {capabilities.map(({ title, icon: Icon, copy }) => <article key={title}><span><Icon size={19} /></span><h2>{title}</h2><p>{copy}</p></article>)}
      </section>
      <section id="architecture" className="landing-architecture"><div><h2>How an analysis runs</h2><p>One checkpointed workflow connects business intent to evidence-backed results.</p></div>
        <div className="architecture-steps"><span><Layers3 size={16} /> Intent &amp; metrics</span><ArrowRight size={15} />
          <span><ShieldCheck size={16} /> SQL policy</span><ArrowRight size={15} /><span><Database size={16} /> PostgreSQL</span>
          <ArrowRight size={15} /><span><FileCheck2 size={16} /> Evidence report</span></div>
      </section>
    </main>
    <footer className="landing-footer"><Brand dark /><span>Open source · MIT License</span><Link href="/evaluations">Evaluation results <ArrowUpRight size={13} /></Link></footer>
  </div>;
}
