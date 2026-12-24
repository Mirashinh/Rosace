"""Importing, listing and removing recordings."""

from __future__ import annotations

import hashlib
import shutil
import time
import uuid
from pathlib import Path
from typing import BinaryIO

from .audio import compute_peaks, decode, probe
from .config import Settings
from .db import Database
from .schemas import Song, SongUpdate


class Library:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db

    def audio_path(self, song_id: str) -> Path:
        return self.settings.library_dir / song_id / "audio.flac"

    def peaks_path(self, song_id: str) -> Path:
        return self.settings.library_dir / song_id / "peaks.i8"

    def import_file(self, stream: BinaryIO, filename: str) -> tuple[Song, bool]:
        """Returns the song and whether it was already in the library."""
        name = Path(filename.replace("\\", "/")).name or "recording"
        song_id = uuid.uuid4().hex
        # Work in a hidden folder and rename at the end, so a crash or a bad
        # file never leaves a half-imported song behind.
        staging = self.settings.library_dir / f".import-{song_id}"
        staging.mkdir(parents=True)
        try:
            suffix = Path(name).suffix.lower()
            source = staging / f"source{suffix if suffix[1:].isalnum() else ''}"
            digest = hashlib.sha256()
            with source.open("wb") as out:
                while chunk := stream.read(1 << 20):
                    digest.update(chunk)
                    out.write(chunk)
            source_hash = digest.hexdigest()

            if existing := self._find_by_hash(source_hash):
                return existing, True

            info = probe(source)
            duration = decode(source, staging / "audio.flac")
            compute_peaks(staging / "audio.flac").tofile(staging / "peaks.i8")
            staging.rename(self.settings.library_dir / song_id)
            with self.db.connect() as db:
                db.execute(
                    "INSERT INTO songs (id, source_hash, title, artist, original_filename, format,"
                    " sample_rate, channels, duration, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (song_id, source_hash, info.title or Path(name).stem, info.artist, name)
                    + (info.format, info.sample_rate, info.channels, duration, time.time()),
                )
            return self.get(song_id), False
        finally:
            shutil.rmtree(staging, ignore_errors=True)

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
        if fields.get("title", "") is None:
            del fields["title"]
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
