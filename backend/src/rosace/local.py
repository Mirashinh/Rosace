"""Credentials and filesystem ownership for the local Mac server."""

from __future__ import annotations

import fcntl
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from secrets import compare_digest, token_urlsafe

from fastapi import Request

MEDIA = re.compile(r"/api/songs/[^/]+/(audio|video|stems/[^/]+/audio)$")


class LocalSession:
    def __init__(self, port: int, data_dir: Path, dev_port: int | None = None):
        self.hosts = {f"127.0.0.1:{port}"}
        if dev_port:
            self.hosts.add(f"127.0.0.1:{dev_port}")
        self.profile = sha256(os.fsencode(data_dir.resolve())).hexdigest()[:32]
        self.token = token_urlsafe(32)
        self.media = token_urlsafe(32)

    def launch_url(self, port: int) -> str:
        return (
            f"http://127.0.0.1:{port}/#session={self.token}&media={self.media}"
            f"&profile={self.profile}"
        )

    def allows(self, request: Request) -> bool:
        if compare_digest(
            request.headers.get("authorization", "").encode(), f"Bearer {self.token}".encode()
        ):
            return True
        path = request.url.path
        media = request.query_params.get("media", "")
        return (
            request.method in {"GET", "HEAD"}
            and (path == "/api/events" or bool(MEDIA.fullmatch(path)))
            and compare_digest(media.encode(), self.media.encode())
        )


def private_directory(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid():
        raise PermissionError(f"Rosace needs a folder owned by your Mac account: {path}")
    path.chmod(0o700)


@contextmanager
def lock_library(path: Path) -> Iterator[None]:
    private_directory(path)
    with (path / ".rosace.lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Rosace is already open for this library.") from error
        yield
