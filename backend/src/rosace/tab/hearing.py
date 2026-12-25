"""Which notes there are: what Guitab and MuScriptor hear becomes one list.

A note both hear is sure. If the guitar was isolated cleanly, notes that only one model hears are
added too. Otherwise only sure notes are kept: in a stem with traces of trumpets and strings, most
of the others were not guitar.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from ..models.base import RawNotes, RawTab
from ..models.guitab.vendor.notes import extract_notes
from ..schemas import TuningChoice
from .parts import CHORD, STANDARD, Heard, Neck
from .rhythm import sixteenth

STRUCK = 0.45  # how sure Guitab must be of an attack; the model's own setting
LOW_NOTES = 5  # this many below the low E, and one note in a hundred, mean Drop D
SAME_NOTE = 0.05  # seconds between two models hearing one note
ROLLED = 0.2  # and in a slow roll, where one model reports the whole chord at a single moment
ONE_ROLL = 0.95  # of a sixteenth: the longest roll, as a chord may be struck again after that
ONE_MOMENT = 0.015  # MuScriptor starts all notes of a chord together
ECHO = 0.1  # the same pitch struck again sooner than this is one note heard twice
LATENESS = 0.008  # MuScriptor is this much earlier than Guitab, on average


def find_neck(other: RawNotes | None, choice: TuningChoice = "auto", capo: int = 0) -> Neck:
    """The chosen tuning, or Drop D if there are low notes that standard tuning does not have.

    Guitab only knows standard tuning, so guessing needs the second opinion. Other tunings
    are not recognised, and neither is a capo.
    """
    if choice != "auto":
        return Neck(choice, capo)
    standard, drop_d = Neck("standard", capo), Neck("drop_d", capo)
    if other is None:
        return standard
    low = other.pitch[other.pitch < standard.lowest]
    enough = len(low) >= max(LOW_NOTES, len(other.pitch) / 100)
    return drop_d if enough and np.percentile(low, 10) >= drop_d.lowest else standard


def combine(
    tab: RawTab,
    other: RawNotes | None,
    neck: Neck = Neck(),
    clean: bool = True,
    beats: np.ndarray | None = None,
) -> list[Heard]:
    """``beats`` tell how fast the music is, and so how slowly a chord can be rolled."""
    first = [
        Heard(n["pitch"], n["onset"], n["offset"], None, n["string"], struck=n["onset"])
        for n in extract_notes(
            tab.frets.astype(np.float32), tab.onsets.astype(np.float32), {"onset": STRUCK}
        )
    ]
    if other is None:
        return _without_echoes(first)
    second = [
        Heard(int(p), float(a) + LATENESS, float(b) + LATENESS, None)
        for p, a, b in zip(other.pitch, other.onset, other.offset, strict=True)
    ]

    def slowest(time: float) -> float:
        return max(min(ROLLED, ONE_ROLL * sixteenth(beats, time)), SAME_NOTE)

    second, rolls = _one_roll_each(second, first, slowest)
    by_pitch: dict[int, list[Heard]] = {}
    for note in second:
        by_pitch.setdefault(note.pitch, []).append(note)

    shared, alone = [], first
    # The closest pairs first. What is left on both sides after that is mostly one note that the
    # models hear at different moments, as in a roll.
    for slowly in (False, True):
        unmatched = []
        for note in alone:
            close = by_pitch.get(note.pitch, [])
            twin = min(close, key=lambda n: abs(n.onset - note.onset), default=None)
            if twin and abs(twin.onset - note.onset) <= (
                slowest(note.onset) if slowly else SAME_NOTE
            ):
                by_pitch[note.pitch] = [n for n in by_pitch[note.pitch] if n is not twin]
                end = max(note.offset, twin.offset)
                # MuScriptor's starts sit closer to the beat, so its timing is used.
                shared.append(
                    Heard(note.pitch, twin.onset, end, True, note.string, struck=note.onset)
                )
            else:
                unmatched.append(replace(note, sure=False))
        alone = unmatched
    # Guitab may hear a string of a roll twice. MuScriptor heard one chord, so it is one.
    chords = [note for note in second if id(note) in rolls]
    alone = [
        note
        for note in alone
        if not any(
            c.pitch == note.pitch and abs(c.onset - note.onset) <= slowest(note.onset)
            for c in chords
        )
    ]
    # Guitab cannot hear below its lowest string, so there MuScriptor is on its own.
    below = [
        n for notes in by_pitch.values() for n in notes if neck.lowest <= n.pitch < STANDARD[6]
    ]
    if not clean:
        return _without_echoes(shared + [replace(note, sure=False) for note in below])
    alone += [replace(note, sure=False) for note in below]
    alone += [
        replace(note, sure=False)
        for notes in by_pitch.values()
        for note in notes
        if note.pitch >= STANDARD[6]
    ]

    return _without_echoes(shared + sorted(alone, key=lambda n: n.onset))


def _one_roll_each(
    second: list[Heard], first: list[Heard], slowest: Callable[[float], float]
) -> tuple[list[Heard], set[int]]:
    """MuScriptor's notes with every chord once, and the ids of those that belong to a chord.

    It reports a chord at one moment, but a slow roll sometimes two or three times in a row. Guitab
    hears strings one by one. If it hears none of them twice, the hand moved only once.
    """
    moments: list[list[Heard]] = []
    for note in second:
        if moments and note.onset - moments[-1][0].onset <= ONE_MOMENT:
            moments[-1].append(note)
        else:
            moments.append([note])

    def pitches(moment: list[Heard]) -> set[int]:
        return {n.pitch for n in moment}

    def struck_once(start: float, end: float, chord: set[int]) -> bool:
        times: dict[int, list[float]] = {}
        for n in first:
            if n.pitch in chord and start - SAME_NOTE <= n.onset <= end + SAME_NOTE:
                times.setdefault(n.pitch, []).append(n.onset)
        return all(max(t) - min(t) <= slowest(t[0]) for t in times.values())

    kept, rolls, i = [], set(), 0
    while i < len(moments):
        run = [moments[i]]
        while i + len(run) < len(moments):
            following = moments[i + len(run)]
            here, there = pitches(run[-1]), pitches(following)
            # Sometimes it begins with only a part of the chord.
            again = len(here) > 1 and len(there) >= CHORD and (here <= there or there <= here)
            near = following[0].onset - run[-1][0].onset <= slowest(following[0].onset)
            if not (again and near and struck_once(run[0][0].onset, following[0].onset, there)):
                break
            run.append(following)
        i += len(run)
        if len(run) == 1:
            notes = run[0]
        else:
            middle = float(np.median([moment[0].onset for moment in run]))
            longest = {}
            for note in itertools.chain(*run):
                end = max(note.offset, longest[note.pitch].offset if note.pitch in longest else 0)
                longest[note.pitch] = replace(note, onset=middle, offset=end)
            notes = list(longest.values())
        kept += notes
        if len(notes) >= CHORD:
            rolls |= {id(note) for note in notes}
    return kept, rolls


def _without_echoes(notes: list[Heard]) -> list[Heard]:
    """Drop repeats too fast to be played. Earlier in the list wins."""
    kept: dict[int, list[Heard]] = {}
    for note in notes:
        same = kept.setdefault(note.pitch, [])
        if all(abs(n.onset - note.onset) >= ECHO for n in same):
            same.append(note)
    return sorted(itertools.chain(*kept.values()), key=lambda n: (n.onset, n.pitch))
