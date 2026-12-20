"""Capture the public replay from completed analysis runs on seeded PostgreSQL."""

import argparse
import json
import secrets
from pathlib import Path

import httpx
import plotly.io as pio
from app.agents.recipes import EXAMPLES

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public" / "replay"


def capture(origin: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    exports = OUT / "exports"
    exports.mkdir(exist_ok=True)
    with httpx.Client(base_url=origin, headers={"X-QueryPilot-Session": secrets.token_urlsafe(32)}, timeout=90) as client:
        health = client.get("/api/health").raise_for_status().json()
        assert health["reference_date"] == "2026-01-01" and health["dialect"] == "postgres"
        data = {
            "reference_date": health["reference_date"],
            "examples": [{"id": key, "question": question} for key, question in EXAMPLES],
            "reports": {},
            "schema": client.get("/api/schema").raise_for_status().json(),
            "metrics": client.get("/api/metrics").raise_for_status().json(),
        }
        for key, question in [*EXAMPLES, ("regional_revenue", "Show net revenue by region.")]:
            client.headers["X-QueryPilot-Session"] = secrets.token_urlsafe(32)
            run = client.post("/api/analysis", json={
                "question": question, "mode": "deep" if key == "south_decline" else "quick",
            }).raise_for_status().json()
            stream = client.get(f"/api/analysis/{run['id']}/events").raise_for_status()
            assert "event: state" in stream.text
            view = client.get(f"/api/analysis/{run['id']}").raise_for_status().json()
            if view["status"] != "completed":
                raise SystemExit(f"{key} could not be recorded: {view.get('error') or view.get('pending')}")
            data["reports"][key] = view
            for name, extension in (("pdf", "pdf"), ("csv", "csv"), ("sql", "sql"), ("markdown", "md")):
                response = client.get(f"/api/analysis/{run['id']}/export/{name}").raise_for_status()
                (exports / f"{key}.{extension}").write_bytes(response.content)
            chart = view["report"]["chart"]
            if chart:
                (exports / f"{key}.html").write_text(pio.to_html(
                    {"data": chart["data"], "layout": chart["layout"]}, include_plotlyjs="cdn", full_html=True,
                ), encoding="utf-8")
            print(f"Captured {key}", flush=True)
        (OUT / "gallery.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    artifact = ROOT / "evaluations" / "results.json"
    if artifact.exists():
        (OUT / "evaluations.json").write_bytes(artifact.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    capture(parser.parse_args().origin)
