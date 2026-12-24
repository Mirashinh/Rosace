"""Fetching one YouTube video, at the user's request, with yt-dlp."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .audio import MAX_DURATION, AudioError

Progress = Callable[[str, float | None], None]

HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
MAX_BYTES = 2_000_000_000
# H.264 plays in every browser without converting. 720p is enough to see fingers.
FORMAT = (
    "bv*[vcodec^=avc1][height<=720]+ba[ext=m4a]/b[vcodec^=avc1][height<=720]/bv*[height<=720]+ba/b"
)


class ImportCancelled(Exception):
    """The person stopped the import."""


@dataclass(frozen=True)
class Download:
    path: Path
    title: str
    artist: str | None


def watch_url(link: str) -> str:
    """The plain address of the one video a link points to.

    Rebuilding the address from the video id drops playlists and tracking, and
    means yt-dlp is never handed another website.
    """
    link = link.strip()
    parts = urlsplit(link if "://" in link else f"https://{link}")
    path = [p for p in parts.path.split("/") if p]
    video = ""
    if parts.scheme in ("http", "https"):
        if parts.hostname == "youtu.be" and path:
            video = path[0]
        elif parts.hostname in HOSTS and path == ["watch"]:
            video = parse_qs(parts.query).get("v", [""])[0]
        elif parts.hostname in HOSTS and len(path) == 2 and path[0] in ("shorts", "live", "embed"):
            video = path[1]
    if not VIDEO_ID.fullmatch(video):
        raise AudioError("This is not a link to a YouTube video.")
    return f"https://www.youtube.com/watch?v={video}"


def download(url: str, folder: Path, progress: Progress) -> Download:
    """Save the video as one MP4. ``progress`` may raise to stop."""
    from yt_dlp import YoutubeDL  # slow to import, and rarely needed
    from yt_dlp.utils import DownloadError

    wanted = done = 0  # bytes: of everything, and of the parts already finished

    def on_download(event: dict) -> None:
        nonlocal done
        received = done + (event.get("downloaded_bytes") or 0)
        progress("Downloading", min(received / wanted, 1) if wanted else None)
        if event["status"] == "finished":
            done = received

    options = {
        "format": FORMAT,
        "merge_output_format": "mp4",
        "outtmpl": str(folder / "source.%(ext)s"),
        "noplaylist": True,
        "max_filesize": MAX_BYTES,
        "js_runtimes": {"node": {}},  # YouTube needs JavaScript; Node is already required
        "progress_hooks": [on_download],
        "postprocessor_hooks": [lambda _: progress("Joining picture and sound", None)],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _Silent(),
        "socket_timeout": 20,
        "cachedir": False,
    }
    progress("Contacting YouTube", None)
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
            progress("Contacting YouTube", None)
            if info.get("is_live") or info.get("live_status") == "is_upcoming":
                raise AudioError("Live videos can only be imported after they end.")
            if (info.get("duration") or 0) > MAX_DURATION:
                raise AudioError(
                    f"Videos longer than {MAX_DURATION // 60} minutes are not supported."
                )
            wanted = sum(
                part.get("filesize") or part.get("filesize_approx") or 0
                for part in info.get("requested_formats") or [info]
            )
            info = ydl.process_ie_result(info, download=True)
    except DownloadError as error:
        raise AudioError(_explain(str(error))) from None
    found = sorted(folder.glob("source.*"))
    if not found:
        raise AudioError("YouTube did not provide this video. Try again later.")
    return Download(
        path=found[0],
        title=info.get("track") or info.get("title") or "YouTube video",
        artist=info.get("artist") or info.get("uploader"),
    )


class _Silent:
    def debug(self, _: str) -> None: ...

    warning = error = debug


def _explain(error: str) -> str:
    """yt-dlp's reasons, in words that say what to do."""
    text = error.lower().replace("requested format is not available", "")
    for clues, meaning in (
        (("private video",), "This video is private."),
        (("confirm your age", "age-restricted"), "This video is age-restricted, so it can't load."),
        (("not a bot", "429"), "YouTube is refusing automatic downloads for now. Try again later."),
        (("not available in your country", "in your country"), "Not available in your country."),
        (("unavailable", "removed", "not available"), "This video is not available."),
        (
            ("resolve", "timed out", "connection", "network"),
            "YouTube can't be reached. Are you online?",
        ),
    ):
        if any(clue in text for clue in clues):
            return meaning
    return (
        "YouTube did not provide this video. It may have changed how it works: update with "
        "'uv lock --project backend --upgrade-package yt-dlp', then restart GuitarAI."
    )
