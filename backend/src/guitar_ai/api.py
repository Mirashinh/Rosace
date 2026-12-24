"""HTTP routes. Thin on purpose: the work happens in the modules below."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from . import __version__
from .analysis.jobs import JobManager
from .analysis.store import AnalysisStore
from .config import Settings
from .library import Library
from .models.registry import MODELS
from .models.weights import is_installed
from .schemas import (
    AnalyzeRequest,
    BeatAnalysis,
    ChordAnalysis,
    ChordLevel,
    Health,
    ImportResult,
    Job,
    ModelInfo,
    Song,
    SongUpdate,
)


class Services:
    def __init__(
        self, settings: Settings, library: Library, store: AnalysisStore, jobs: JobManager
    ):
        self.settings, self.library, self.store, self.jobs = settings, library, store, jobs


def services(request: Request) -> Services:
    return request.app.state.services


S = Annotated[Services, Depends(services)]
router = APIRouter(prefix="/api")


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
        )
        for spec in MODELS.values()
    ]
    status = "ok" if ffmpeg else "degraded"
    return Health(status=status, version=__version__, ffmpeg=ffmpeg, models=models)


@router.get("/songs")
def list_songs(s: S) -> list[Song]:
    return s.library.list()


@router.post("/songs", status_code=201)
def import_song(s: S, file: UploadFile) -> ImportResult:
    song, known = s.library.import_file(file.file, file.filename or "recording")
    return ImportResult(song=song, already_in_library=known)


@router.post("/songs/{song_id}/open")
def open_song(s: S, song_id: str) -> Song:
    return s.library.mark_opened(song_id)


@router.patch("/songs/{song_id}")
def update_song(s: S, song_id: str, change: SongUpdate) -> Song:
    return s.library.update(song_id, change)


@router.delete("/songs/{song_id}", status_code=204)
async def delete_song(s: S, song_id: str) -> Response:
    s.jobs.cancel_song(song_id)
    await run_in_threadpool(s.library.delete, song_id)
    return Response(status_code=204)


def _file(path: Path, media_type: str) -> FileResponse:
    if not path.exists():
        raise LookupError("The audio for this song is missing from the library")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-cache"})


@router.get("/songs/{song_id}/audio")
def song_audio(s: S, song_id: str) -> FileResponse:
    return _file(s.library.audio_path(s.library.get(song_id).id), "audio/flac")


@router.get("/songs/{song_id}/peaks")
def song_peaks(s: S, song_id: str) -> FileResponse:
    """Interleaved int8 (min, max) pairs, 200 per second."""
    return _file(s.library.peaks_path(s.library.get(song_id).id), "application/octet-stream")


@router.get("/songs/{song_id}/beats")
def song_beats(s: S, song_id: str, steady: bool = True) -> BeatAnalysis | None:
    return s.store.beats(song_id, s.library.get(song_id).duration, steady)


@router.get("/songs/{song_id}/chords")
def song_chords(s: S, song_id: str, level: ChordLevel = "standard") -> ChordAnalysis | None:
    return s.store.chords(s.library.get(song_id).id, level)


# Job routes are async so they run on the event loop that owns the queue.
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
    """Server-Sent Events: every job change, as it happens."""

    async def stream():
        yield ": connected\n\n"
        async for job in s.jobs.events():
            yield f"data: {job.model_dump_json()}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )
