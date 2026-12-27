"""Running models, and the stream that tells how far they are."""

from __future__ import annotations

import shutil

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from .. import __version__
from ..models.registry import MODELS
from ..models.weights import is_installed
from ..schemas import (
    AnalyzeRequest,
    ChatGPTStatus,
    Health,
    Job,
    ModelInfo,
    ReviewState,
)
from .services import S

router = APIRouter()


@router.get("/health")
def health(s: S) -> Health:
    ffmpeg = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    models = [
        ModelInfo(
            id=spec.id,
            kind=spec.kind,
            name=spec.name,
            description=spec.description,
            version=spec.version,
            weights_license=spec.weights_license,
            size_bytes=spec.weights.size_bytes,
            installed=is_installed(spec, s.settings.weights_dir),
            manual_page=spec.manual_page,
        )
        for spec in MODELS.values()
        # Without an address there is nothing to offer to somebody who does not have the file.
        if spec.weights.url or is_installed(spec, s.settings.weights_dir)
    ]
    status = "ok" if ffmpeg else "degraded"
    return Health(status=status, version=__version__, ffmpeg=ffmpeg, models=models)


@router.get("/songs/{song_id}/jobs")
async def song_jobs(s: S, song_id: str) -> list[Job]:
    return s.jobs.latest(song_id)


@router.post("/songs/{song_id}/analyze", status_code=202)
async def analyze(s: S, song_id: str, request: AnalyzeRequest) -> list[Job]:
    return s.jobs.submit(song_id, request)


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(s: S, job_id: str) -> Job:
    return s.jobs.cancel(job_id)


@router.get("/events")
async def events(s: S) -> StreamingResponse:
    """Server-Sent Events: every change, as it happens. Those without a name are jobs."""
    names = {ReviewState: "event: review\n", ChatGPTStatus: "event: chatgpt\n"}

    async def stream():
        yield ": connected\n\n"
        async for change in s.jobs.events():
            yield f"{names.get(type(change), '')}data: {change.model_dump_json()}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )
