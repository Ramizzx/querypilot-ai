import asyncio
import logging
from datetime import UTC, datetime

from langsmith import Client

LOGGER = logging.getLogger("querypilot")


async def trace_duration(enabled: bool, step: str, elapsed_ms: float, status: str) -> None:
    if not enabled:
        return

    def send() -> None:
        try:
            client = Client(hide_inputs=True, hide_outputs=True, auto_batch_tracing=False, timeout_ms=1500)
            try:
                now = datetime.now(UTC)
                client.create_run(
                    name=step, inputs={}, outputs={}, run_type="chain", start_time=now,
                    end_time=now, extra={"metadata": {"duration_ms": elapsed_ms, "status": status}},
                )
            finally:
                client.close()
        except Exception:
            LOGGER.info("LangSmith stage telemetry was unavailable.")

    await asyncio.to_thread(send)
