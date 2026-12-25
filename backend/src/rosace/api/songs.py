"""The library: importing, opening, changing and deleting songs, and their files."""

from __future__ import annotations

import asyncio
import json
import logging
import threading

from fastapi import APIRouter, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from ..audio import AudioError
from ..schemas import (
    ImportResult,
    Song,
    SongUpdate,
    YouTubeImport,
)
from ..youtube import ImportCancelled, watch_url
from .services import S, send_file

log = logging.getLogger("rosace.api")
router = APIRouter()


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


@router.get("/songs/{song_id}/audio")
def song_audio(s: S, song_id: str) -> FileResponse:
    return send_file(s.library.audio_path(s.library.get(song_id).id), "audio/flac")


@router.get("/songs/{song_id}/video")
def song_video(s: S, song_id: str) -> FileResponse:
    """The picture without sound. Browsers ask for parts of it, to seek."""
    return send_file(s.library.video_path(s.library.get(song_id).id), "video/mp4")


@router.get("/songs/{song_id}/peaks")
def song_peaks(s: S, song_id: str) -> FileResponse:
    """Interleaved int8 (min, max) pairs, 200 per second."""
    return send_file(s.library.peaks_path(s.library.get(song_id).id), "application/octet-stream")
