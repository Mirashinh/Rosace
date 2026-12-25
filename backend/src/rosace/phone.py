"""Rosace on an iPhone: a second, much smaller door on the home network.

The app itself only ever answers this Mac (``main.py``). This module is the one exception. It is
closed until the owner opens it in Settings, and closed again when the app restarts. Behind it is
a separate application that knows nothing but the routes in ``READABLE`` and the pairing:

* a phone may read songs, beats, chords, sound and instruments. It can change nothing;
* every request needs the token that pairing gave to that phone. Here we only keep its hash;
* pairing needs a code that is shown in Settings, works once, and dies after five minutes or
  five wrong attempts;
* the door is opened on the Mac's address in the home network, not on every address it has, and
  closes by itself when that address changes.

What it does not have is encryption: whoever can listen on that network can read what is sent.
The interface and the documentation say so.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import ipaddress
import logging
import secrets
import socket
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from urllib.parse import urlencode

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import results, songs
from .api.services import S, Services
from .db import Database
from .schemas import PairRequest, PairResult, Phone, PhoneSong, PhoneStatus

log = logging.getLogger("rosace.phone")

PORT = 8322
CODE_DIGITS = 8
CODE_SECONDS = 5 * 60
CODE_ATTEMPTS = 5
WATCH_SECONDS = 15
SEEN_EVERY = 60  # seconds between notes of when a phone was last here
PAIR_BYTES = 2_000  # a pairing request is tiny, and comes from somebody we do not know yet


class PhoneError(Exception):
    """Something the owner can do something about, in plain words."""


class PairingCode:
    """One code at a time, only in memory."""

    def __init__(self, now: Callable[[], float] = time.time):
        self._now = now  # the clock on the wall: a code must not outlive a night of sleep
        self._lock = threading.Lock()
        self._code: str | None = None
        self._until = 0.0
        self._attempts = 0

    def renew(self) -> None:
        with self._lock:
            self._code = f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}}"
            self._until = self._now() + CODE_SECONDS
            self._attempts = CODE_ATTEMPTS

    def forget(self) -> None:
        with self._lock:
            self._code = None

    def shown(self) -> tuple[str, float] | None:
        """The code and the seconds it has left, while it works."""
        with self._lock:
            return (self._code, self._until - self._now()) if self._works() else None

    def _works(self) -> bool:
        if self._code is not None and self._now() >= self._until:
            self._code = None
        return self._code is not None

    def redeem(self, attempt: str) -> bool:
        """Right only once. Attempts are counted one by one, however many arrive together."""
        with self._lock:
            if not self._works():
                return False
            if hmac.compare_digest(attempt.encode(), self._code.encode()):
                self._code = None
                return True
            self._attempts -= 1
            if self._attempts <= 0:
                self._code = None
            return False


def _hash(token: str) -> str:
    # A random token of 256 bits cannot be guessed, so it needs no slow password hash.
    return hashlib.sha256(token.encode()).hexdigest()


class Phones:
    """The phones that are paired with this Mac."""

    def __init__(self, db: Database):
        self.db = db

    def add(self, name: str) -> str:
        """Returns the token. It is not kept here, so it cannot be shown again."""
        token = secrets.token_urlsafe(32)
        with self.db.connect() as db:
            db.execute(
                "INSERT INTO phones (id, name, token_hash, paired_at) VALUES (?,?,?,?)",
                (uuid.uuid4().hex, name, _hash(token), time.time()),
            )
        return token

    def list(self) -> list[Phone]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT id, name, paired_at, last_seen_at FROM phones ORDER BY paired_at DESC"
            ).fetchall()
        return [Phone(**dict(row)) for row in rows]

    def remove(self, phone_id: str) -> None:
        with self.db.connect() as db:
            if not db.execute("DELETE FROM phones WHERE id = ?", (phone_id,)).rowcount:
                raise LookupError("This phone is not paired")

    def knows(self, token: str) -> bool:
        """Compares with every phone, in the same time whether or not one fits."""
        wanted, found = _hash(token), None
        with self.db.connect() as db:
            for row in db.execute("SELECT id, token_hash, last_seen_at FROM phones"):
                if hmac.compare_digest(row["token_hash"], wanted):
                    found = row
            now = time.time()
            if found and now - (found["last_seen_at"] or 0) > SEEN_EVERY:
                db.execute("UPDATE phones SET last_seen_at = ? WHERE id = ?", (now, found["id"]))
        return found is not None


def _known_phone(request: Request) -> None:
    kind, _, token = request.headers.get("authorization", "").partition(" ")
    if kind.lower() != "bearer" or not request.app.state.phones.knows(token.strip()):
        raise HTTPException(
            401, "This iPhone is not connected to this Mac.", {"WWW-Authenticate": "Bearer"}
        )


def _phone_songs(s: S) -> list[PhoneSong]:
    return [PhoneSong(**song.model_dump()) for song in s.library.list()]


def _phone_song(s: S, song_id: str) -> PhoneSong:
    return PhoneSong(**s.library.get(song_id).model_dump())


# Everything a phone can read. Adding a line here opens it to the network: think first.
READABLE: dict[str, Callable] = {
    "/api/songs": _phone_songs,
    "/api/songs/{song_id}": _phone_song,
    "/api/songs/{song_id}/beats": results.song_beats,
    "/api/songs/{song_id}/chords": results.song_chords,
    "/api/songs/{song_id}/peaks": songs.song_peaks,
    "/api/songs/{song_id}/audio": songs.song_audio,
    "/api/songs/{song_id}/stems": results.song_stems,
    "/api/songs/{song_id}/stems/{name}/audio": results.stem_audio,
}


async def _pair(request: Request) -> PairResult:
    """The only request without a token: a code for a token."""
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > PAIR_BYTES:
            raise HTTPException(413, "Too much was sent")
    try:
        wish = PairRequest.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "The code could not be read") from None
    if not request.app.state.code.redeem(wish.code):
        # The same answer for a wrong, an old and a used code, so that it teaches nothing.
        raise HTTPException(403, "This code does not work. Make a new one on your Mac.")
    name = "".join(c for c in wish.name if c.isprintable()).strip() or "iPhone"
    token = await run_in_threadpool(request.app.state.phones.add, name)
    return PairResult(token=token, mac=request.app.state.mac)


def create_phone_app(services: Services, phones: Phones, code: PairingCode, mac: str) -> FastAPI:
    """What the network sees. Without pages, documentation or anything of the main app."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.state.services, app.state.phones, app.state.code = services, phones, code
    app.state.mac = mac

    readable = APIRouter(dependencies=[Depends(_known_phone)])
    for path, answer in READABLE.items():
        readable.add_api_route(path, answer, methods=["GET"])
    app.include_router(readable)
    app.add_api_route("/api/pair", _pair, methods=["POST"])

    @app.middleware("http")
    async def no_websites(request: Request, call_next):
        """The phone app never sends an origin. Web pages do, and have no business here."""
        if "origin" in request.headers:
            return JSONResponse({"detail": "Not found"}, 404)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(StarletteHTTPException)
    async def refused(_: Request, error: StarletteHTTPException):
        if error.status_code in (404, 405):  # another method is as unknown as another address
            return JSONResponse({"detail": "Not found"}, 404)
        return JSONResponse({"detail": error.detail}, error.status_code, error.headers)

    @app.exception_handler(RequestValidationError)
    async def unknown_instrument(_: Request, __: RequestValidationError):
        return JSONResponse({"detail": "Not found"}, 404)

    @app.exception_handler(LookupError)
    async def missing(_: Request, error: LookupError):
        if isinstance(error, (KeyError, IndexError)):
            raise error  # a bug, not a missing song
        return JSONResponse({"detail": str(error)}, 404)

    return app


def _ask_system(*command: str) -> str:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


HOME_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def is_home_address(address: str) -> bool:
    try:
        return any(ipaddress.ip_address(address) in network for network in HOME_NETWORKS)
    except ValueError:
        return False


def home_address() -> str | None:
    """The Mac's address on Wi-Fi or a cable. Never one of a VPN, and never a public one."""
    route = _ask_system("/sbin/route", "-n", "get", "default")
    default = next((line.split()[-1] for line in route.splitlines() if "interface:" in line), None)
    names = [name for _, name in socket.if_nameindex() if name.startswith("en")]
    for name in sorted(names, key=lambda name: name != default):
        address = _ask_system("/usr/sbin/ipconfig", "getifaddr", name)
        if is_home_address(address):
            return address
    return None


def mac_names() -> tuple[str, str | None]:
    """What the owner calls this Mac, and the name that finds it when its address changes."""
    local = _ask_system("/usr/sbin/scutil", "--get", "LocalHostName")
    shown = _ask_system("/usr/sbin/scutil", "--get", "ComputerName") or local or "Mac"
    return shown, f"{local}.local" if local else None


class _QuietServer(uvicorn.Server):
    """Ctrl+C belongs to the main server, which closes this one."""

    @contextlib.contextmanager
    def capture_signals(self):
        yield


class PhoneAccess:
    """Opens and closes the door. Its methods run on the event loop of the main server."""

    def __init__(
        self,
        services: Services,
        db: Database,
        port: int = PORT,
        find_address: Callable[[], str | None] = home_address,
    ):
        self.phones = Phones(db)
        self.code = PairingCode()
        self.port = port
        self._services = services
        self.find_address = find_address
        self._address: str | None = None
        self._local_name: str | None = None
        self._server: _QuietServer | None = None
        self._tasks: list[asyncio.Task] = []
        self._message: str | None = None
        self._changing = asyncio.Lock()

    @property
    def is_open(self) -> bool:
        return self._server is not None

    async def open(self) -> None:
        async with self._changing:
            if self.is_open:
                return
            self._message = None
            address = await run_in_threadpool(self.find_address)
            if not address:
                raise PhoneError("This Mac is not on a home network. Connect it to your Wi-Fi.")
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                listener.bind((address, self.port))
            except OSError:
                listener.close()
                raise PhoneError(
                    f"Port {self.port} is used by another program. Close it, then try again."
                ) from None
            mac, self._local_name = await run_in_threadpool(mac_names)
            config = uvicorn.Config(
                create_phone_app(self._services, self.phones, self.code, mac),
                log_level="warning",
                access_log=False,  # requests carry tokens, and nobody needs a list of them
                server_header=False,
                proxy_headers=False,
                lifespan="off",
                limit_concurrency=40,
                timeout_graceful_shutdown=1,
            )
            self._address, self._server = address, _QuietServer(config)
            self._tasks = [
                asyncio.create_task(self._server.serve(sockets=[listener])),
                asyncio.create_task(self._watch(address)),
            ]
            self.code.renew()

    async def close(self, message: str | None = None) -> None:
        async with self._changing:
            self.code.forget()
            self._message = message
            if not self._server:
                return
            serving, watching = self._tasks
            self._server.should_exit = True
            if watching is not asyncio.current_task():
                watching.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await serving
            self._server, self._address, self._tasks = None, None, []

    async def _watch(self, address: str) -> None:
        """Another network is another decision, so a change of address closes the door."""
        while True:
            await asyncio.sleep(WATCH_SECONDS)
            if await run_in_threadpool(self.find_address) != address:
                await self.close("Your Mac changed networks, so iPhone access was turned off.")
                return

    def new_code(self) -> None:
        if not self.is_open:
            raise PhoneError("Turn on iPhone access first.")
        self.code.renew()

    def status(self) -> PhoneStatus:
        shown = self.code.shown() if self.is_open else None
        link = None
        if shown:
            parts = {"host": self._address, "port": self.port, "code": shown[0]}
            if self._local_name:
                parts["name"] = self._local_name
            link = f"rosace://pair?{urlencode(parts)}"
        return PhoneStatus(
            on=self.is_open,
            address=self._address,
            port=self.port,
            code=shown[0] if shown else None,
            code_seconds=shown[1] if shown else None,
            link=link,
            phones=self.phones.list(),
            message=self._message,
        )
