"""Application factory and entry point."""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .analysis.jobs import JobManager
from .analysis.store import AnalysisStore
from .api import Services, router
from .audio import AudioError
from .config import PROJECT_ROOT, Settings
from .db import Database
from .library import Library
from .phone import PORT, PhoneAccess, PhoneError
from .review.chatgpt import ChatGPT
from .review.errors import ReviewError
from .review.manager import ReviewManager
from .review.reviewer import ChatGPTReviewer, Reviewer

LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def create_app(
    settings: Settings | None = None,
    chatgpt: ChatGPT | None = None,
    reviewer: Reviewer | None = None,
    phone_port: int = PORT,
) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    db = Database(settings.database)
    library = Library(settings, db)
    store = AnalysisStore(settings, db)
    jobs = JobManager(settings, db, library, store)
    chatgpt = chatgpt or ChatGPT(settings.offline)
    reviewer = reviewer or ChatGPTReviewer(chatgpt)
    reviews = ReviewManager(library, store, reviewer, settings.offline)
    reviews.on_change = jobs.announce
    chatgpt.on_change = jobs.announce
    services = Services(settings, library, store, jobs, chatgpt, reviewer, reviews)
    phone = PhoneAccess(services, db, phone_port)  # closed until the owner opens it

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        jobs.start()
        yield
        await phone.close()
        await reviews.cancel()
        await chatgpt.cancel_sign_in()
        await jobs.stop()

    app = FastAPI(title="Rosace", version=__version__, lifespan=lifespan)
    app.state.services, app.state.phone = services, phone

    @app.middleware("http")
    async def only_this_computer(request: Request, call_next):
        """Any website you visit can send requests to localhost. Refuse them."""
        host = urlsplit(f"//{request.headers.get('host', '')}").hostname
        origin = request.headers.get("origin")
        if host not in LOCAL_HOSTS or (origin and urlsplit(origin).hostname not in LOCAL_HOSTS):
            return JSONResponse({"detail": "Rosace only answers this computer"}, 403)
        return await call_next(request)

    @app.exception_handler(LookupError)
    async def not_found(_: Request, error: LookupError):
        if isinstance(error, (KeyError, IndexError)):
            raise error  # a bug, not a missing song
        return JSONResponse({"detail": str(error)}, 404)

    @app.exception_handler(AudioError)
    @app.exception_handler(ValueError)
    async def bad_input(_: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, 422)

    @app.exception_handler(ReviewError)
    @app.exception_handler(PhoneError)
    async def not_now(_: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, 409)

    app.include_router(router)
    built_ui = PROJECT_ROOT / "frontend" / "dist"
    if built_ui.exists():
        app.mount("/", StaticFiles(directory=built_ui, html=True))
    return app


def main() -> None:
    parser = argparse.ArgumentParser(prog="rosace")
    parser.add_argument("--port", type=int, default=8321)
    args = parser.parse_args()
    # Localhost only. iPhones have a door of their own, see phone.py.
    # Open pages hold an event stream, so do not wait for them to close.
    uvicorn.run(
        create_app(phone_port=args.port + 1),
        host="127.0.0.1",
        port=args.port,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )


if __name__ == "__main__":
    main()
