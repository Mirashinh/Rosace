"""HTTP routes. Thin on purpose: the work happens in the modules below."""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import threading
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from . import __version__
from .analysis.jobs import JobManager
from .analysis.store import AnalysisStore
from .audio import AudioError
from .config import Settings
from .library import Library
from .models.base import StemName
from .models.registry import MODELS
from .models.weights import is_installed
from .review.chatgpt import ChatGPT
from .review.manager import ReviewManager
from .review.reviewer import Reviewer
from .schemas import (
    AnalyzeRequest,
    BeatAnalysis,
    ChatGPTStatus,
    ChordAnalysis,
    ChordLevel,
    CorrectionsUpdate,
    Health,
    ImportResult,
    Job,
    ModelInfo,
    OriginalTab,
    ReviewModel,
    ReviewRequest,
    ReviewState,
    SignInRequest,
    Song,
    SongUpdate,
    StemAnalysis,
    StrumAnalysis,
    TabAnalysis,
    TabReading,
    YouTubeImport,
)
from .youtube import ImportCancelled, watch_url

log = logging.getLogger("guitar_ai.api")


class Services:
    def __init__(
        self,
        settings: Settings,
        library: Library,
        store: AnalysisStore,
        jobs: JobManager,
        chatgpt: ChatGPT,
        reviewer: Reviewer,
        reviews: ReviewManager,
    ):
        self.settings, self.library, self.store, self.jobs = settings, library, store, jobs
        self.chatgpt, self.reviewer, self.reviews = chatgpt, reviewer, reviews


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
            manual_page=spec.manual_page,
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


@router.post("/songs/youtube")
async def import_youtube(s: S, body: YouTubeImport) -> StreamingResponse:
    """One JSON object per line: progress, then either a result or an error.

    Closing the request cancels the download.
    """
    watch_url(body.url)  # a wrong link is refused before the answer starts
    loop = asyncio.get_running_loop()
    lines: asyncio.Queue[dict | None] = asyncio.Queue()
    stopped = threading.Event()

    def put(line: dict | None) -> None:
        loop.call_soon_threadsafe(lines.put_nowait, line)

    def progress(stage: str, fraction: float | None) -> None:
        if stopped.is_set():
            raise ImportCancelled
        put({"stage": stage, "progress": fraction})

    def work() -> None:
        try:
            song, known = s.library.import_youtube(body.url, progress)
            put(ImportResult(song=song, already_in_library=known).model_dump())
        except ImportCancelled:
            pass
        except AudioError as error:
            put({"error": str(error)})
        except Exception:
            log.exception("YouTube import failed")
            put({"error": "Something unexpected went wrong. The terminal shows the details."})
        finally:
            put(None)

    async def stream():
        threading.Thread(target=work, daemon=True).start()
        try:
            while (line := await lines.get()) is not None:
                yield json.dumps(line) + "\n"
        finally:
            stopped.set()

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@router.post("/songs/{song_id}/open")
def open_song(s: S, song_id: str) -> Song:
    return s.library.mark_opened(song_id)


@router.patch("/songs/{song_id}")
def update_song(s: S, song_id: str, change: SongUpdate) -> Song:
    return s.library.update(song_id, change)


@router.delete("/songs/{song_id}", status_code=204)
async def delete_song(s: S, song_id: str) -> Response:
    s.jobs.cancel_song(song_id)
    await s.reviews.cancel(song_id)
    await run_in_threadpool(s.library.delete, song_id)
    return Response(status_code=204)


def _file(path: Path, media_type: str) -> FileResponse:
    if not path.exists():
        raise LookupError("A file for this song is missing from the library")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-cache"})


@router.get("/songs/{song_id}/audio")
def song_audio(s: S, song_id: str) -> FileResponse:
    return _file(s.library.audio_path(s.library.get(song_id).id), "audio/flac")


@router.get("/songs/{song_id}/video")
def song_video(s: S, song_id: str) -> FileResponse:
    """The picture without sound. Browsers ask for parts of it, to seek."""
    return _file(s.library.video_path(s.library.get(song_id).id), "video/mp4")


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


@router.get("/songs/{song_id}/tab")
def song_tab(
    s: S,
    song_id: str,
    steady: bool = True,
    reading: TabReading = "combined",
    corrected: bool = True,
) -> TabAnalysis | None:
    """Needs beats, separated instruments and Guitab. None until all three are there."""
    return s.store.tab(s.library.get(song_id), steady, reading, corrected)


@router.get("/songs/{song_id}/original")
def song_original(s: S, song_id: str) -> OriginalTab | None:
    """The real tab, if this recording belongs to GuitarSet. Needs no analysis."""
    song = s.library.get(song_id)
    return s.store.originals.of(song, s.library.audio_path(song.id))


@router.put("/songs/{song_id}/corrections")
def correct_tab(
    s: S,
    song_id: str,
    body: CorrectionsUpdate,
    steady: bool = True,
    reading: TabReading = "combined",
) -> TabAnalysis | None:
    """Replaces all corrections of a song, and answers with the tab that follows."""
    song = s.library.get(song_id)
    s.store.corrections.save(song.id, body.corrections)
    return s.store.tab(song, steady, reading)


@router.get("/songs/{song_id}/strums")
def song_strums(s: S, song_id: str, steady: bool = True) -> StrumAnalysis | None:
    """Needs everything a tab needs, and the strumming model."""
    return s.store.strums(s.library.get(song_id), steady)


@router.get("/songs/{song_id}/stems")
def song_stems(s: S, song_id: str) -> StemAnalysis | None:
    return s.store.stems(s.library.get(song_id).id)


@router.get("/songs/{song_id}/stems/{name}/audio")
def stem_audio(s: S, song_id: str, name: StemName) -> FileResponse:
    """For "other", everything that is not in a named stem."""
    filename = "rest.flac" if name == "other" else f"{name}.flac"
    return _file(s.store.stem_file(song_id, filename), "audio/flac")


@router.get("/songs/{song_id}/stems/guitar/peaks")
def guitar_peaks(s: S, song_id: str) -> FileResponse:
    """Like the peaks of the recording, for the guitar alone."""
    return _file(s.store.stem_file(song_id, "guitar.i8"), "application/octet-stream")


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
    """Server-Sent Events: every change, as it happens. Those without a name are jobs."""
    names = {ReviewState: "event: review\n", ChatGPTStatus: "event: chatgpt\n"}

    async def stream():
        yield ": connected\n\n"
        async for change in s.jobs.events():
            yield f"{names.get(type(change), '')}data: {change.model_dump_json()}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
    )


# -- the optional AI review ----------------------------------------------------
# Only these routes can lead to a request to OpenAI, and only "sign-in", "models" and "review" do.


@router.get("/chatgpt")
async def chatgpt_status(s: S) -> ChatGPTStatus:
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-in", status_code=202)
async def sign_in(s: S, body: SignInRequest) -> ChatGPTStatus:
    """Opens the browser. The event stream tells how it went."""
    await s.chatgpt.sign_in(body.account)
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-in/cancel")
async def cancel_sign_in(s: S) -> ChatGPTStatus:
    await s.chatgpt.cancel_sign_in()
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-out")
async def sign_out(s: S) -> ChatGPTStatus:
    await s.reviews.cancel()
    await s.chatgpt.sign_out()
    return await s.chatgpt.status()


@router.get("/chatgpt/models")
async def chatgpt_models(s: S) -> list[ReviewModel]:
    return await s.reviewer.models()


@router.get("/songs/{song_id}/review")
def song_review(s: S, song_id: str, steady: bool = True) -> ReviewState | None:
    """How far the review of the current draft is, and what one would send. Sends nothing."""
    return s.reviews.state(song_id, steady)


@router.post("/songs/{song_id}/review", status_code=202)
async def start_review(s: S, song_id: str, body: ReviewRequest) -> ReviewState:
    return await s.reviews.start(song_id, body)


@router.post("/songs/{song_id}/review/cancel", status_code=204)
async def cancel_review(s: S, song_id: str) -> Response:
    await s.reviews.cancel(song_id)
    return Response(status_code=204)
