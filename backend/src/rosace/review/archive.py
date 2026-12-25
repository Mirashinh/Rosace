"""Reviews in the database. A review belongs to one song and to one exact draft of its tab."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass

from ..db import Database
from .edits import Edit


@dataclass(frozen=True)
class Review:
    id: str
    model: str
    model_name: str
    error: str | None


@dataclass(frozen=True)
class Finished:
    """What became of one passage. Passages that are still to do have no row."""

    status: str  # "done" or "failed"
    error: str | None
    edits: list[Edit]
    refused: int


class Archive:
    def __init__(self, db: Database):
        self._db = db

    def latest(self, song_id: str, draft: str) -> Review | None:
        with self._db.connect() as db:
            row = db.execute(
                "SELECT id, model, model_name, error FROM reviews WHERE song_id = ? AND draft = ?"
                " ORDER BY created_at DESC LIMIT 1",
                (song_id, draft),
            ).fetchone()
        return Review(**dict(row)) if row else None

    def create(self, song_id: str, draft: str, model: str, model_name: str) -> Review:
        review = Review(uuid.uuid4().hex, model, model_name, None)
        with self._db.connect() as db:
            db.execute(
                "INSERT INTO reviews (id, song_id, draft, model, model_name, created_at)"
                " VALUES (?,?,?,?,?,?)",
                (review.id, song_id, draft, model, model_name, time.time()),
            )
        return review

    def explain(self, review_id: str, error: str | None) -> None:
        """Why a review stopped, or None once it goes on."""
        with self._db.connect() as db:
            db.execute("UPDATE reviews SET error = ? WHERE id = ?", (error, review_id))

    def passages(self, review_id: str) -> dict[int, Finished]:
        with self._db.connect() as db:
            rows = db.execute(
                "SELECT * FROM review_passages WHERE review_id = ? ORDER BY number", (review_id,)
            ).fetchall()
        return {
            row["number"]: Finished(
                row["status"],
                row["error"],
                [Edit(**edit) for edit in json.loads(row["edits"])],
                row["refused"],
            )
            for row in rows
        }

    def finish(self, review_id: str, number: int, result: Finished) -> None:
        with self._db.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO review_passages"
                " (review_id, number, status, error, edits, refused, finished_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    review_id,
                    number,
                    result.status,
                    result.error,
                    json.dumps([asdict(edit) for edit in result.edits]),
                    result.refused,
                    time.time(),
                ),
            )

    def edits(self, song_id: str, draft: str) -> list[Edit]:
        review = self.latest(song_id, draft)
        if not review:
            return []
        return [edit for passage in self.passages(review.id).values() for edit in passage.edits]
