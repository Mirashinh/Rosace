"""Application factory and entry point."""

from __future__ import annotations

import argparse
import os
import socket
import threading
import webbrowser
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
from .local import LocalSession, lock_library
from .phone import PORT, PhoneAccess, PhoneError
from .review.chatgpt import ChatGPT
from .review.errors import ReviewError
from .review.manager import ReviewManager
from .review.reviewer import ChatGPTReviewer, Reviewer

LOCAL_HOSTS = {"127.0.0.1", "localhost"}

# What the page may load: only what this app serves. WebAssembly stretches time, alphaTab and the
# sound worklet start from blobs, and React sets styles on elements. "frame-ancestors" stops a
# website from showing Rosace invisibly and having you click in it.
PAGE_RULES = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'wasm-unsafe-eval' blob:",
        "worker-src 'self' blob:",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data: blob:",
        "media-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ]
)
SAFETY = {
    "Content-Security-Policy": PAGE_RULES,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def _from_another_site(request: Request) -> bool:
    """A picture or a script on a website sends no origin, but the browser says where it is from.
    Following a link to Rosace is fine."""
    headers = request.headers
    return (
        headers.get("sec-fetch-site") == "cross-site"
        and headers.get("sec-fetch-dest") != "document"
    )


def create_app(
    settings: Settings | None = None,
    chatgpt: ChatGPT | None = None,
    reviewer: Reviewer | None = None,
    phone_port: int = PORT,
    local_session: LocalSession | None = None,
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

    # No documentation pages: they would load scripts from the internet.
    app = FastAPI(
        title="Rosace", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.state.services, app.state.phone = services, phone

    @app.middleware("http")
    async def only_this_computer(request: Request, call_next):
        """Any website you visit can send requests to localhost. Refuse them."""
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if local_session:
            local = host in local_session.hosts and (not origin or origin == f"http://{host}")
        else:
            local = urlsplit(f"//{host}").hostname in LOCAL_HOSTS and (
                not origin or urlsplit(origin).hostname in LOCAL_HOSTS
            )
        if not local or _from_another_site(request):
            return JSONResponse({"detail": "Rosace only answers this computer"}, 403, SAFETY)
        private = request.url.path == "/api" or request.url.path.startswith("/api/")
        if private and local_session and not local_session.allows(request):
            return JSONResponse(
                {"detail": "Open Rosace with its launcher to start a private session."},
                403,
                SAFETY,
            )
        response = await call_next(request)
        response.headers.update(SAFETY)
        if private:
            response.headers["Cache-Control"] = "no-store"
        return response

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
    parser.add_argument("--dev-port", type=int)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    settings = Settings.from_env()
    try:
        with lock_library(settings.data_dir), socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", args.port))
            except OSError:
                if args.dev_port:
                    raise
                listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            session = LocalSession(port, settings.data_dir, args.dev_port)
            app = create_app(
                settings, phone_port=(port + 1 if port < 65535 else PORT), local_session=session
            )
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    log_level="warning",
                    access_log=False,
                    proxy_headers=False,
                    timeout_graceful_shutdown=1,
                )
            )
            url = session.launch_url(args.dev_port or port)
            if args.no_open:
                print(f"Open this private Rosace link: {url}", flush=True)
            else:
                launch = threading.Timer(1, webbrowser.open, args=[url])
                launch.daemon = True
                launch.start()
            server.run(sockets=[listener])
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
