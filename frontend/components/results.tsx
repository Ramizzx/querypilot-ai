import { CircleHelp, Rows3 } from "lucide-react";
import type { KPI, Result, Scalar } from "@/lib/types";
import { labelCode, numberText } from "@/lib/api";

function cell(value: Scalar, column: string): string {
  if (value === null) return "—";
  if (typeof value === "number") {
    if (column.endsWith("_pct")) return numberText(value, "percent");
    if (column.endsWith("_pp")) return numberText(value) + " pp";
    if (/revenue|_usd|_value|^spend|_cost/.test(column)) return numberText(value, "currency");
    return numberText(value);
  }
  return String(value);
}

export function DataTable({ result, limit = 80 }: { result: Result; limit?: number }) {
  return (
    <div className="data-table-wrap">
      <table className="data-table">
        <thead><tr>{result.columns.map((column) => <th key={column} scope="col">{labelCode(column)}</th>)}</tr></thead>
        <tbody>{result.rows.slice(0, limit).map((row, rowNumber) => <tr key={rowNumber}>
          {row.map((value, index) => <td key={result.columns[index]} className={typeof value === "number" ? "numeric-cell" : undefined}>{cell(value, result.columns[index])}</td>)}
        </tr>)}</tbody>
      </table>
      {!result.rows.length && <div className="inline-empty"><Rows3 size={17} />No rows matched these filters.</div>}
      {(result.truncated || result.rows.length > limit) && <p className="table-note">Showing up to {Math.min(limit, result.rows.length)} rows.</p>}
    </div>
  );
}

export function KPICards({ cards, onSelect }: { cards: KPI[]; onSelect?: (queryId: string) => void }) {
  if (!cards.length) return null;
  return <div className="kpi-grid">{cards.map((card, index) => (
    <div className="kpi-card" key={card.label + index}>
      <div className="kpi-label">{card.label}
        {onSelect && <button title="View data source" aria-label={"View source for " + card.label}
          className="source-dot" onClick={() => onSelect(card.reference.query_id)}><CircleHelp size={13} /></button>}
      </div>
      <strong>{typeof card.value === "number" ? numberText(card.value, card.format) : card.value ?? "—"}</strong>
      {card.delta !== null && <span className="kpi-delta">{numberText(card.delta, "percent")}</span>}
    </div>
  ))}</div>;
}
