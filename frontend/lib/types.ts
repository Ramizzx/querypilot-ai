import type { Data, Layout } from "plotly.js";

export type Scalar = string | number | boolean | null;
export type Mode = "quick" | "deep" | "sql";
export type Source = "demo" | "live";
export type ChartKind = "auto" | "line" | "bar" | "stacked" | "pie" | "scatter" | "heatmap" | "table";
export type Status = "running" | "clarification" | "approval" | "completed" | "failed" | "cancelled";

export interface AnalysisInput {
  question: string;
  mode: Mode;
  source: Source;
  model?: string;
  previous_id?: string;
  execute_sql?: boolean;
  chart?: ChartKind;
  filters?: { start?: string; end?: string; region?: string; returning_only?: boolean };
}

export interface Plan {
  cost: number | null;
  estimated_rows: number | null;
  operations: string[];
  nodes?: { name: string; depth: number; estimated_rows: number | null; cost: number | null }[];
}

export interface Result {
  id: string;
  columns: string[];
  rows: Scalar[][];
  duration_ms: number;
  row_count: number;
  truncated: boolean;
  plan?: Plan | null;
}

export interface Step {
  step: string;
  label: string;
  status: "running" | "done" | "waiting" | "error";
  detail: string | null;
  timestamp: string;
  duration_ms: number | null;
}

export interface Evidence {
  task: string;
  title: string;
  sql: string;
  tables: string[];
  filters: Record<string, Scalar>;
  metrics: string[];
  plan?: Plan | null;
  result: Result | null;
}

export interface Reference {
  query_id: string;
  row: number;
  column: string;
  value: Scalar;
}

export interface KPI {
  label: string;
  value: Scalar;
  format: "number" | "currency" | "percent";
  delta: number | null;
  reference: Reference;
}

export interface Chart {
  kind: ChartKind;
  title: string;
  query_id: string;
  data: Data[];
  layout: Partial<Layout>;
}

export interface Report {
  title: string;
  summary: string;
  findings: { text: string; references: Reference[] }[];
  kpis: KPI[];
  evidence: Evidence[];
  checks: { name: string; status: "pass" | "warning"; detail: string }[];
  chart: Chart | null;
  assumptions: string[];
  limitations: string[];
  suggestions: string[];
  usage: { input_tokens: number | null; output_tokens: number | null; estimated_usd: number | null };
}

export interface Analysis {
  id: string;
  question: string;
  mode: Mode;
  source: Source;
  status: Status;
  created_at: string;
  duration_ms: number | null;
  events: Step[];
  pending: { kind: "clarification" | "approval"; message: string; sql?: string; title?: string } | null;
  report: Report | null;
  error: string | null;
}

export interface Health {
  status: "ready" | "degraded";
  dataset: string;
  reference_date: string;
  fiscal_start_month: number;
  dialect: string;
  demo_available: boolean;
  sql_enabled: boolean;
  live_requires_token: boolean;
  models: { id: string; provider: string; model: string }[];
}

export interface SchemaTable {
  description: string;
  key: string;
  columns: Record<string, string>;
  kind: "table" | "view";
}
export interface Relationship {
  source: string;
  target: string;
  cardinality: string;
  physical: boolean;
}
export interface Schema {
  schema: string;
  tables: Record<string, SchemaTable>;
  relationships: Relationship[];
}
export interface Metric {
  name: string;
  description: string;
  calculation: string;
  grain: string;
  date_field: string;
  tables: string[];
  dimensions: string[];
  rules: string[];
  synonyms: string[];
}

export interface Pin {
  id: string;
  label: string;
  analysis_id: string;
  query_id: string;
  question: string;
  filter_question?: string | null;
  source: Source;
  mode: Mode;
  created_at: string;
  evidence: Evidence;
  chart: Chart | null;
  kpis: KPI[];
}

export interface SqlValidation {
  accepted: boolean;
  message: string;
  sql: string | null;
  formatted: string | null;
  params: Record<string, Scalar>;
  tables: string[];
  plan: Plan | null;
  requires_approval: boolean;
  approval_id: string | null;
  explanation: string | null;
}
export interface SqlOutput {
  validation: SqlValidation;
  result: Result;
}
export interface SqlHistory {
  id: string;
  sql: string;
  params: Record<string, Scalar>;
  row_count: number;
  duration_ms: number;
}

export interface Evaluation {
  status: string;
  message?: string;
  dataset?: string;
  reference_date?: string;
  date?: string;
  model?: string;
  config?: Record<string, string | number | boolean>;
  metrics?: Record<string, number | null>;
  categories?: { category: string; passed: number; total: number }[];
  models?: { model: string; total: number; execution_success_rate: number | null; result_correctness: number | null; p95_latency_ms: number | null; estimated_cost_per_analysis_usd: number | null }[];
  cases?: { id: string; question: string; category: string; passed: boolean; latency_ms: number; detail?: string }[];
  limitations?: string[];
}

export interface Gallery {
  reference_date: string;
  examples: { id: string; question: string }[];
  reports: Record<string, Analysis>;
  schema: Schema;
  metrics: Record<string, Metric>;
}
