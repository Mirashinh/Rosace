"""Importing, listing and removing recordings."""

from __future__ import annotations

import hashlib
import shutil
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from .audio import AudioError, compute_peaks, decode, extract_video, probe
from .config import Settings
from .db import Database
from .schemas import Song, SongUpdate
from .youtube import Progress, download, watch_url


class Library:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db

    def audio_path(self, song_id: str) -> Path:
        return self.settings.library_dir / song_id / "audio.flac"

    def peaks_path(self, song_id: str) -> Path:
        return self.settings.library_dir / song_id / "peaks.i8"

    def video_path(self, song_id: str) -> Path:
        return self.settings.library_dir / song_id / "video.mp4"

    @contextmanager
    def _staging(self) -> Iterator[Path]:
        """Work in a hidden folder that is renamed at the end, so a crash or a bad
        file never leaves a half-imported song behind."""
        staging = self.settings.library_dir / f".import-{uuid.uuid4().hex}"
        staging.mkdir(parents=True)
        try:
            yield staging
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def import_file(self, stream: BinaryIO, filename: str) -> tuple[Song, bool]:
        """Returns the song and whether it was already in the library."""
        name = Path(filename.replace("\\", "/")).name or "recording"
        with self._staging() as staging:
            suffix = Path(name).suffix.lower()
            source = staging / f"source{suffix if suffix[1:].isalnum() else ''}"
            with source.open("wb") as out:
                shutil.copyfileobj(stream, out, 1 << 20)
            return self._add(staging, source, name)

    def import_youtube(self, link: str, progress: Progress) -> tuple[Song, bool]:
        """Download one video and add it like any other file."""
        url = watch_url(link)
        with self.db.connect() as db:
            row = db.execute("SELECT id FROM songs WHERE source_url = ?", (url,)).fetchone()
        if row:
            return self.get(row["id"]), True
        if self.settings.offline:
            raise AudioError("Downloads are turned off (GUITAR_AI_OFFLINE).")
        with self._staging() as staging:
            video = download(url, staging, progress)

            def still_wanted() -> None:
                progress("Preparing picture and sound", None)

            still_wanted()
            return self._add(
                staging,
                video.path,
                video.path.name,
                title=video.title,
                artist=video.artist,
                url=url,
                before_saving=still_wanted,
            )

    def _add(
        self,
        staging: Path,
        source: Path,
        name: str,
        title: str | None = None,
        artist: str | None = None,
        url: str | None = None,
        before_saving: Callable[[], None] = lambda: None,
    ) -> tuple[Song, bool]:
        with source.open("rb") as file:
            source_hash = hashlib.file_digest(file, "sha256").hexdigest()
        if existing := self._find_by_hash(source_hash):
            return existing, True

        info = probe(source)
        duration = decode(source, staging / "audio.flac", align=info.video is not None)
        compute_peaks(staging / "audio.flac").tofile(staging / "peaks.i8")
        if info.video:
            extract_video(source, staging / "video.mp4", info.video)
        before_saving()
        song_id = uuid.uuid4().hex
        staging.rename(self.settings.library_dir / song_id)
        row = {
            "id": song_id,
            "source_hash": source_hash,
            "title": title or info.title or Path(name).stem,
            "artist": artist or info.artist,
            "original_filename": name,
            "format": info.format,
            "sample_rate": info.sample_rate,
            "channels": info.channels,
            "duration": duration,
            "created_at": time.time(),
            "has_video": info.video is not None,
            "source_url": url,
        }
        with self.db.connect() as db:
            db.execute(
                f"INSERT INTO songs ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(row.values()),
            )
        return self.get(song_id), False

    def _find_by_hash(self, source_hash: str) -> Song | None:
        with self.db.connect() as db:
            row = db.execute(
                "SELECT id FROM songs WHERE source_hash = ?", (source_hash,)
            ).fetchone()
        return self.get(row["id"]) if row else None

    def source_hash(self, song_id: str) -> str:
        with self.db.connect() as db:
            row = db.execute("SELECT source_hash FROM songs WHERE id = ?", (song_id,)).fetchone()
        if not row:
            raise LookupError("Song not found")
        return row["source_hash"]

    def _query(self, where: str = "", args: tuple = ()) -> list[Song]:
        with self.db.connect() as db:
            rows = db.execute(
                "SELECT songs.*, (SELECT group_concat(kind) FROM active_runs"
                " WHERE song_id = songs.id) AS kinds"
                f" FROM songs {where} ORDER BY created_at DESC",
                args,
            ).fetchall()
        return [
            Song(**{**dict(r), "analyzed": sorted(r["kinds"].split(",")) if r["kinds"] else []})
            for r in rows
        ]

    def list(self) -> list[Song]:
        return self._query()

    def get(self, song_id: str) -> Song:
        songs = self._query("WHERE id = ?", (song_id,))
        if not songs:
            raise LookupError("Song not found")
        return songs[0]

    def mark_opened(self, song_id: str) -> Song:
        with self.db.connect() as db:
            db.execute("UPDATE songs SET last_opened_at = ? WHERE id = ?", (time.time(), song_id))
        return self.get(song_id)

    def update(self, song_id: str, change: SongUpdate) -> Song:
        fields = change.model_dump(exclude_unset=True)
        # Only an artist can be cleared.
        fields = {k: v for k, v in fields.items() if v is not None or k == "artist"}
        if fields:
            assignments = ", ".join(f"{name} = ?" for name in fields)  # names come from the schema
            with self.db.connect() as db:
                db.execute(
                    f"UPDATE songs SET {assignments} WHERE id = ?", (*fields.values(), song_id)
                )
        return self.get(song_id)

    def delete(self, song_id: str) -> None:
        """Remove the recording and everything derived from it."""
        source_hash = self.source_hash(song_id)
        with self.db.connect() as db:
            runs = db.execute(
                "SELECT id FROM runs WHERE source_hash = ?", (source_hash,)
            ).fetchall()
            db.execute("DELETE FROM songs WHERE id = ?", (song_id,))
            db.execute("DELETE FROM runs WHERE source_hash = ?", (source_hash,))
        shutil.rmtree(self.settings.library_dir / song_id, ignore_errors=True)
        for run in runs:
            shutil.rmtree(self.settings.analysis_dir / run["id"], ignore_errors=True)
