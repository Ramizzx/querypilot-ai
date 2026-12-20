"use client";

import { useEffect, useRef } from "react";
import type { Chart } from "@/lib/types";

export function Plot({ chart, height = 260 }: { chart: Chart; height?: number }) {
  const target = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = target.current;
    if (!container) return;
    let disposed = false;
    let purge: (() => void) | undefined;
    let resize: ResizeObserver | undefined;
    import("plotly.js-dist-min").then(async ({ default: plotly }) => {
      if (disposed) return;
      await plotly.react(container, chart.data, { ...chart.layout, height }, {
        responsive: true, displayModeBar: false, displaylogo: false, scrollZoom: false,
      });
      if (disposed) {
        plotly.purge(container);
        return;
      }
      purge = () => plotly.purge(container);
      resize = new ResizeObserver(() => {
        if (!disposed && container.isConnected && container.clientWidth) {
          void Promise.resolve(plotly.Plots.resize(container)).catch(() => undefined);
        }
      });
      resize.observe(container);
    }).catch(() => {
      if (!disposed) container.textContent = "The interactive chart could not be displayed. The result table is available.";
    });
    return () => {
      disposed = true;
      resize?.disconnect();
      purge?.();
    };
  }, [chart, height]);
  return <div key={chart.query_id + ":" + chart.kind} ref={target} className="plotly-slot" style={{ height }} role="img" aria-label={chart.title} />;
}
