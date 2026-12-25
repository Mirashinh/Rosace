"""Tabs that were measured, not guessed: the recordings of GuitarSet.

GuitarSet (Xi et al., CC BY 4.0) has 360 short recordings, made with a pickup for each string, so
every string and fret in it is known. If the owner imports one of them, it is recognised by its
sound and its original tab is shown. That tab never mixes with a generated one, and no model
touches it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import soundfile as sf

from ..db import Database
from ..models.guitab.vendor.notes import OPEN_PITCH
from ..music.measures import build_beats, build_measures
from ..schemas import ChordEvent, OriginalTab, Song, WrittenTab
from .fingerprint import FINER, compare, fingerprint
from .parts import Arrangement, Heard, Neck
from .rhythm import quantize
from .writing import write_tab

CLIPS = Path(__file__).parent.parent / "guitarset" / "clips.npz"
SAME = 0.72  # equal bits: copies of a clip reach 0.87, other recordings stay below 0.60
TRIMMED = 5.0  # seconds a copy may be longer or shorter
BEATS_PER_BAR = 4  # in every clip
FLATS = {"C#": "Db", "D#": "Eb", "F#": "Gb", "G#": "Ab", "A#": "Bb"}


@dataclass(frozen=True)
class Match:
    clip: int
    later: float  # seconds that the recording is later than the clip
    likeness: float


@cache
def _clips() -> dict[str, np.ndarray]:
    with np.load(CLIPS, allow_pickle=False) as arrays:
        return dict(arrays)


def _part(clips: dict[str, np.ndarray], kind: str, clip: int) -> slice:
    ends = clips[f"{kind}_ends"]
    return slice(int(ends[clip - 1]) if clip else 0, int(ends[clip]))


def recognise(audio: Path, duration: float) -> Match | None:
    """Which clip this is. Songs of an ordinary length are ruled out without reading them."""
    clips = _clips()
    candidates = np.flatnonzero(np.abs(clips["seconds"] - duration) <= TRIMMED)
    if not len(candidates):
        return None
    ours = fingerprint(*sf.read(audio, dtype="float32"), finer=FINER)
    best = Match(0, 0.0, 0.0)
    for clip in candidates.tolist():
        for version in (2 * clip, 2 * clip + 1):  # as recorded by microphone, and by pickup
            likeness, later = compare(ours, clips["prints"][_part(clips, "print", version)])
            if likeness > best.likeness:
                best = Match(clip, later, likeness)
    return best if best.likeness >= SAME else None


def write_original(match: Match, duration: float) -> OriginalTab:
    clips, clip, later = _clips(), match.clip, match.later
    beats = np.arange(clips["beats"][clip]) * 60 / clips["bpm"][clip] + later
    downbeats = beats[::BEATS_PER_BAR]
    beats, downbeats = (t[(t >= -0.02) & (t < duration)] for t in (beats, downbeats))
    measures = build_measures(build_beats(beats, downbeats, None), duration)

    part = _part(clips, "note", clip)
    notes = [
        Heard(
            OPEN_PITCH[string] + fret,
            start + later,
            end + later,
            None,
            string,
            struck=start + later,
        )
        for (start, end), (string, fret) in zip(
            clips["note_times"][part].tolist(), clips["note_places"][part].tolist(), strict=True
        )
        if start + later >= 0
    ]
    groups, _ = quantize(notes, measures, beats, by_string=True)
    for group in groups:
        group.positions = [(n.string, n.pitch - OPEN_PITCH[n.string]) for n in group.notes]
    written = sum(len(group.notes) for group in groups)
    tab = write_tab(Arrangement(groups, len(notes) - written, Neck()), measures, beats)

    part = _part(clips, "chord", clip)
    chords = []
    for (start, end), label in zip(
        clips["chord_times"][part].tolist(), clips["chord_labels"][part].tolist(), strict=True
    ):
        root, quality = label.split(":")
        root = FLATS.get(root, root)
        chords.append(
            ChordEvent(
                start=max(start + later, 0.0),
                end=min(end + later, duration),
                label=f"{root}:{quality}",
                root=root,
                quality=quality,
                confidence=None,
            )
        )
    return OriginalTab(
        source="GuitarSet",
        clip=str(clips["names"][clip]),
        likeness=round(match.likeness, 3),
        tab=WrittenTab(
            bars=tab.bars,
            notes=tab.notes,
            left_out=tab.left_out,
            tuning=[tab.neck.tuned(string) for string in range(1, 7)],
            tuning_name=tab.neck.name,
            capo=0,
        ),
        chords=[c for c in chords if c.end > c.start],
    )


class Originals:
    """Remembers which songs were recognised, so that each is listened to once."""

    def __init__(self, db: Database):
        self._db = db

    def of(self, song: Song, audio: Path) -> OriginalTab | None:
        if song.duration > _clips()["seconds"].max() + TRIMMED:
            return None
        with self._db.connect() as db:
            row = db.execute("SELECT * FROM originals WHERE song_id = ?", (song.id,)).fetchone()
        if row:
            known = row["clip"] is not None
            match = (
                Match(self._number(row["clip"]), row["later"], row["likeness"]) if known else None
            )
        else:
            match = recognise(audio, song.duration)
            self._remember(song.id, match)
        return write_original(match, song.duration) if match else None

    @staticmethod
    def _number(name: str) -> int:
        return _clips()["names"].tolist().index(name)

    def _remember(self, song_id: str, match: Match | None) -> None:
        found = (
            (str(_clips()["names"][match.clip]), match.later, match.likeness)
            if match
            else (None, None, None)
        )
        with self._db.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO originals (song_id, clip, later, likeness, checked_at)"
                " VALUES (?,?,?,?,?)",
                (song_id, *found, time.time()),
            )
