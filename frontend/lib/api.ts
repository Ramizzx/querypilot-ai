import type { Analysis, Gallery, Step } from "./types";

export const replayOnly = process.env.NEXT_PUBLIC_REPLAY_ONLY === "true";
export const githubUrl = process.env.NEXT_PUBLIC_GITHUB_URL || "https://github.com/Ramizzx/querypilot-ai";
const origin = process.env.NEXT_PUBLIC_API_ORIGIN?.replace(/\/$/, "") ?? "";

let galleryPromise: Promise<Gallery> | undefined;
export function gallery(): Promise<Gallery> {
  if (!galleryPromise) {
    galleryPromise = fetch("/replay/gallery.json").then((response) => {
      if (!response.ok) throw new Error("The seeded report bundle is unavailable.");
      return response.json() as Promise<Gallery>;
    }).catch((error) => {
      galleryPromise = undefined;
      throw error;
    });
  }
  return galleryPromise;
}

export function session(): string {
  const existing = localStorage.getItem("querypilot.session");
  if (existing && /^[A-Za-z0-9_-]{43}$/.test(existing)) return existing;
  const secret = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))))
    .replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
  localStorage.setItem("querypilot.session", secret);
  return secret;
}

function headers(input?: HeadersInit): Headers {
  const result = new Headers(input);
  result.set("X-QueryPilot-Session", session());
  return result;
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const prepared = headers(init.headers);
  if (init.body) prepared.set("Content-Type", "application/json");
  const response = await fetch(origin + "/api" + path, { ...init, headers: prepared, cache: "no-store" });
  if (!response.ok && path !== "/health") {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === "string" ? error.detail : "QueryPilot could not complete the request.");
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}

export async function followEvents(
  id: string,
  count: number,
  onStep: (item: Step) => void,
  signal: AbortSignal,
): Promise<Analysis> {
  let cursor = count;
  const local = new AbortController();
  const cancel = () => local.abort();
  signal.addEventListener("abort", cancel, { once: true });
  if (signal.aborted) cancel();
  const options = { signal: local.signal };
  const path = "/analysis/" + id;
  const pause = (delay: number) => new Promise<void>((resolve) => setTimeout(resolve, delay));

  async function status() {
    const view = await api<Analysis>(path, options);
    while (cursor < view.events.length) onStep(view.events[cursor++]);
    return view;
  }

  // Some reverse proxies delay event chunks. Read the persisted status in
  // parallel so a stalled stream cannot leave a completed report spinning.
  async function poll(): Promise<Analysis> {
    let failures = 0;
    while (!local.signal.aborted) {
      await pause(1600);
      local.signal.throwIfAborted();
      try {
        const view = await status();
        if (view.status !== "running") return view;
        failures = 0;
      } catch (error) {
        failures += 1;
        if (local.signal.aborted || failures === 5) throw error;
      }
    }
    throw local.signal.reason;
  }

  async function stream(): Promise<Analysis> {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      const prepared = headers({ Accept: "text/event-stream", "Last-Event-ID": String(cursor) });
      try {
        const response = await fetch(origin + "/api" + path + "/events", {
          headers: prepared, ...options, cache: "no-store",
        });
        if (!response.ok || !response.body) throw new Error("The activity stream is unavailable.");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let packet = "";
        try {
          while (true) {
            const next = await reader.read();
            if (next.done) break;
            packet += decoder.decode(next.value, { stream: true });
            let boundary = packet.indexOf("\n\n");
            while (boundary >= 0) {
              const lines = packet.slice(0, boundary).split("\n");
              packet = packet.slice(boundary + 2);
              const type = lines.find((line) => line.startsWith("event: "))?.slice(7);
              const data = lines.find((line) => line.startsWith("data: "))?.slice(6);
              const sequence = Number(lines.find((line) => line.startsWith("id: "))?.slice(4));
              if (type === "step" && data && sequence > cursor) {
                cursor = sequence;
                onStep(JSON.parse(data) as Step);
              }
              if (type === "state") return await status();
              boundary = packet.indexOf("\n\n");
            }
          }
        } finally {
          await reader.cancel().catch(() => undefined);
        }
      } catch (error) {
        if (local.signal.aborted) throw error;
      }
      await pause(300 * (attempt + 1));
    }
    throw new Error("The activity stream disconnected.");
  }

  const polled = poll();
  try {
    return await Promise.race([stream().catch(() => polled), polled]);
  } finally {
    local.abort();
    signal.removeEventListener("abort", cancel);
  }
}

export async function download(path: string, filename: string) {
  const response = await fetch(origin + "/api" + path, { headers: headers() });
  if (!response.ok) throw new Error("This export is unavailable.");
  downloadBlob(await response.blob(), filename);
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const modeNames = { quick: "Quick answer", deep: "Deep analysis", sql: "SQL Assistant" } as const;

export function labelCode(value: string) {
  const special: Record<string, string> = {
    mom_growth_pct: "MoM growth", roi_pct: "ROI", change_pp: "Change (pp)", completed_orders: "Completed orders",
    net_revenue: "Net revenue", average_order_value: "Average order value", revenue_change: "Revenue change",
  };
  return special[value] ?? value.replaceAll("_", " ").replace(/^[a-z]/, (character) => character.toUpperCase());
}

export function numberText(value: number, mode: "number" | "currency" | "percent" = "number") {
  if (mode === "percent") return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(value) + "%";
  return new Intl.NumberFormat("en-US", {
    style: mode === "currency" ? "currency" : "decimal", currency: "USD",
    maximumFractionDigits: mode === "currency" && Math.abs(value) < 1000 ? 2 : mode === "currency" ? 0 : 2,
  }).format(value);
}
