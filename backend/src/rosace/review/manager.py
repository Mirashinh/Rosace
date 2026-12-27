"""Runs a review: passage by passage, one request at a time, and only when asked.

Every passage is asked about twice. The first answer proposes changes, the second look only keeps
or drops them, and a passage without proposals needs no second request. Each finished passage is
stored at once, so stopping, a limit or a lost connection costs at most the one being read.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..analysis.store import AnalysisStore
from ..library import Library
from ..schemas import ChordEvent, ReviewPassage, ReviewRequest, ReviewState, Song
from .archive import Finished, Review
from .edits import (
    SECOND_LOOK,
    TASK,
    Confirmation,
    Edit,
    Passage,
    Proposals,
    draft_key,
    facts,
    proposed,
    read_confirmation,
    read_proposals,
    removed,
    split,
)
from .errors import OFFLINE, ReviewError
from .picture import Chart, Spectrum, listen
from .reviewer import Picture, Question, Reviewer

log = logging.getLogger("rosace.review")

REQUESTS = 2  # at most, for each passage
FRAMES = 6  # of the video, with each request
GIVE_UP = 3  # passages in a row that fail: something else is wrong, so stop spending


@dataclass
class _Draft:
    """One moment of a song's tab. A review keeps using the draft it started from."""

    song: Song
    steady: bool
    key: str
    passages: list[Passage]
    chords: list[ChordEvent]
    guitar: Path
    video: Path | None


@dataclass
class _Running:
    draft: _Draft
    review: Review
    stage: str = "Starting"
    task: asyncio.Task | None = field(default=None, repr=False)


class ReviewManager:
    def __init__(self, library: Library, store: AnalysisStore, reviewer: Reviewer, offline: bool):
        self._library, self._store, self._reviewer = library, store, reviewer
        self._offline = offline
        self._running: _Running | None = None
        self.on_change: Callable[[ReviewState], None] = lambda _: None

    # -- for the interface ---------------------------------------------------

    def state(self, song_id: str, steady: bool = True) -> ReviewState | None:
        """None if there is no tab to review."""
        draft = self._draft(song_id, steady)
        return self._describe(draft) if draft else None

    async def start(self, song_id: str, request: ReviewRequest) -> ReviewState:
        if self._offline:
            raise ReviewError(OFFLINE)
        if self._running:
            raise ReviewError("Another review is still running. Stop it first.")
        draft = await asyncio.to_thread(self._draft, song_id, request.steady)
        if not draft:
            raise ReviewError("There is no tab to review yet.")
        if self._running:  # it may have started while the draft was read
            raise ReviewError("Another review is still running. Stop it first.")
        if not request.video:
            draft.video = None
        archive = self._store.reviews
        review = archive.latest(song_id, draft.key)
        if request.fresh or not review or review.model != request.model:
            review = archive.create(song_id, draft.key, request.model, request.model_name)
        archive.explain(review.id, None)
        done = {n for n, p in archive.passages(review.id).items() if p.status == "done"}
        # Passages asked for by number are read again even if they are done.
        wanted = [
            p
            for p in draft.passages
            if (p.number not in done if request.passages is None else p.number in request.passages)
        ]
        self._running = running = _Running(draft, review)
        running.task = asyncio.create_task(self._run(running, wanted, done))
        return self._describe(draft)

    async def cancel(self, song_id: str | None = None) -> None:
        """Stop the review of this song, or any. Finished passages stay."""
        running = self._running
        if running and song_id in (None, running.draft.song.id):
            running.task.cancel()
            with suppress(asyncio.CancelledError):
                await running.task

    # -- internals -----------------------------------------------------------

    def _draft(self, song_id: str, steady: bool) -> _Draft | None:
        song = self._library.get(song_id)
        if not (made := self._store.draft(song, steady)):
            return None
        arrangement, measures, beats = made
        chords = self._store.chords(song_id, "simple")
        return _Draft(
            song=song,
            steady=steady,
            key=draft_key(arrangement, measures),
            passages=split(arrangement, measures, beats),
            chords=chords.chords if chords else [],
            guitar=self._store.stem_file(song_id, "guitar.flac"),
            video=self._library.video_path(song_id) if song.has_video else None,
        )

    def _describe(self, draft: _Draft) -> ReviewState:
        archive, running = self._store.reviews, self._running
        review = archive.latest(draft.song.id, draft.key)
        results = archive.passages(review.id) if review else {}
        active = running and running.review.id == (review.id if review else None)
        finished = all(p.number in results for p in draft.passages)
        failed = any(result.status == "failed" for result in results.values())
        return ReviewState(
            song_id=draft.song.id,
            steady=draft.steady,
            status="running"
            if active
            else "none"
            if not review
            else "done"
            if finished and not failed
            else "paused",
            stage=running.stage if active else None,
            error=review.error if review else None,
            model_name=review.model_name if review else None,
            passages=[_passage(p, results.get(p.number)) for p in draft.passages],
            requests_per_passage=REQUESTS,
            frames_per_passage=FRAMES if draft.song.has_video else 0,
        )

    async def _run(self, running: _Running, wanted: list[Passage], done: set[int]) -> None:
        draft, archive = running.draft, self._store.reviews
        error, failures = None, 0
        try:
            for count, passage in enumerate(wanted, 1):
                of = f"Passage {count} of {len(wanted)}"
                try:
                    result = await self._review(running, passage, of)
                    failures = 0
                except ReviewError as problem:
                    if problem.then != "skip":
                        raise
                    if passage.number in done:  # what was found earlier is worth more
                        raise
                    result = Finished("failed", str(problem), [], 0)
                    failures += 1
                archive.finish(running.review.id, passage.number, result)
                if failures == GIVE_UP:
                    raise ReviewError("Several passages failed in a row, so the review stopped.")
        except ReviewError as problem:
            error = str(problem)
        except Exception as problem:  # the type only: details could repeat an answer
            log.error("The review failed: %s", type(problem).__name__)
            error = "Something unexpected went wrong. What is finished is kept."
        finally:
            # The reason first: whoever looks in between must not find a stop without one.
            with suppress(Exception):  # the song may have been deleted meanwhile
                archive.explain(running.review.id, error)
            self._running = None
            with suppress(Exception):
                self.on_change(self._describe(draft))

    def _stage(self, running: _Running, text: str) -> None:
        running.stage = text
        self.on_change(self._describe(running.draft))

    async def _review(self, running: _Running, passage: Passage, of: str) -> Finished:
        draft, model = running.draft, running.review.model
        self._stage(running, f"{of}: preparing")
        spectrum = await asyncio.to_thread(_listen, draft.guitar, passage)
        chart = Picture(
            "The isolated guitar.", "image/png", await asyncio.to_thread(_chart, spectrum, passage)
        )
        before = [g for p in draft.passages if p.number == passage.number - 1 for g in p.groups]
        known = facts(passage, draft.chords, before)

        async def ask(instructions: str, shape, extra: dict, moments: list[float]) -> str:
            frames = await asyncio.to_thread(_frames, draft.video, moments)
            return await self._reviewer.ask(
                model,
                Question(
                    instructions=instructions,
                    facts=known | extra,
                    pictures=[chart, *frames],
                    schema_name=shape.__name__.lower(),
                    schema=shape.model_json_schema(),
                ),
            )

        self._stage(running, f"{of}: reading")
        times = [passage.time(g.bar, g.tick) for g in passage.groups]
        text = await ask(TASK, Proposals, {}, times)
        edits, refused = read_proposals(text, passage, spectrum)
        if edits:
            self._stage(running, f"{of}: checking {_changes(len(edits))}")
            times = [passage.time(e.bar, e.tick) for e in edits]
            text = await ask(
                SECOND_LOOK, Confirmation, {"changes": proposed(passage, edits)}, times
            )
            kept = read_confirmation(text, passage, edits)
            refused += len(edits) - len(kept)
            edits = kept
        return Finished("done", None, edits, refused)


def _changes(count: int) -> str:
    return "1 change" if count == 1 else f"{count} changes"


def _passage(passage: Passage, result: Finished | None) -> ReviewPassage:
    edits: list[Edit] = result.edits if result else []
    count = lambda action: sum(e.action == action for e in edits)  # noqa: E731
    return ReviewPassage(
        number=passage.number,
        start=passage.start,
        end=passage.end,
        first_bar=passage.measures[passage.bars[0]].number,
        last_bar=passage.measures[passage.bars[-1]].number,
        notes=len(passage.notes),
        status=result.status if result else "waiting",
        error=result.error if result else None,
        moved=count("move"),
        changed=count("change"),
        added=count("add"),
        removed=removed(passage, edits),
        refused=result.refused if result else 0,
    )


def _listen(guitar: Path, passage: Passage) -> Spectrum:
    neck = passage.neck
    # Above the 20th fret of the high string only overtones are left.
    return listen(guitar, passage.start, passage.end, neck.lowest - 1, neck.tuned(1) + 20)


def _chart(spectrum: Spectrum, passage: Passage) -> bytes:
    bars = [(m.number, m.start) for m in passage.measures]
    return Chart(spectrum, bars, [float(t) for t in passage.beats]).png()


def _frames(video: Path | None, moments: list[float]) -> list[Picture]:
    """Small still pictures, just after attacks: then the hand holds what is heard."""
    if not video or not video.exists() or not shutil.which("ffmpeg"):
        return []
    moments = sorted(set(moments))
    chosen = {moments[i] for i in np.linspace(0, len(moments) - 1, FRAMES).round().astype(int)}
    pictures = []
    for time in sorted(chosen):
        command = ["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{time + 0.06:.3f}", "-i"]
        command += [str(video), "-frames:v", "1", "-vf", "scale=768:-2", "-q:v", "4"]
        command += ["-f", "image2pipe", "-c:v", "mjpeg", "-"]
        with suppress(subprocess.SubprocessError):
            data = subprocess.run(command, capture_output=True, timeout=30, check=True).stdout
            if data:
                pictures.append(Picture(f"Video at {time:.2f} s.", "image/jpeg", data))
    return pictures
