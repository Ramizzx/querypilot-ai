from pydantic import BaseModel
from vercel.queue import Topic, send

from app.api.models import Identifier


class AnalysisJob(BaseModel):
    run: Identifier
    id: Identifier


analysis_jobs = Topic[AnalysisJob]("querypilot-analyses")


async def publish(job: AnalysisJob, retention: int) -> None:
    await send(analysis_jobs, job, idempotency_key=job.id, retention=retention)
