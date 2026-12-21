import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.api.queue import AnalysisJob, analysis_jobs
from app.api.runtime import runtime_context
from app.config import get_settings
from vercel.queue import subscribe


@subscribe(topic=analysis_jobs, consumer_group="analysis-worker", retry_after=5, max_attempts=4, max_concurrency=4)
async def execute_analysis(job: AnalysisJob) -> None:
    settings = get_settings()
    if not settings.queue_enabled:
        raise RuntimeError("The analysis worker requires queued mode.")
    async with runtime_context(settings) as runtime:
        await runtime.process(job)
