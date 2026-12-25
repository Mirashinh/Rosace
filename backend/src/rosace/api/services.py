"""What every route can use, and how a file is sent."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from fastapi.responses import FileResponse

from ..analysis.jobs import JobManager
from ..analysis.store import AnalysisStore
from ..config import Settings
from ..library import Library
from ..review.chatgpt import ChatGPT
from ..review.manager import ReviewManager
from ..review.reviewer import Reviewer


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


def send_file(path: Path, media_type: str) -> FileResponse:
    if not path.exists():
        raise LookupError("A file for this song is missing from the library")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-cache"})
