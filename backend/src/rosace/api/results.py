"""What is known about a song: beats, chords, instruments, tab and strums."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import FileResponse

from ..models.base import StemName
from ..schemas import (
    BeatAnalysis,
    ChordAnalysis,
    ChordLevel,
    CorrectionsUpdate,
    OriginalTab,
    StemAnalysis,
    StrumAnalysis,
    TabAnalysis,
    TabReading,
)
from .services import S, send_file

router = APIRouter()


@router.get("/songs/{song_id}/beats")
def song_beats(s: S, song_id: str, steady: bool = True) -> BeatAnalysis | None:
    return s.store.beats(song_id, s.library.get(song_id).duration, steady)


@router.get("/songs/{song_id}/chords")
def song_chords(s: S, song_id: str, level: ChordLevel = "simple") -> ChordAnalysis | None:
    return s.store.chords(s.library.get(song_id).id, level)


@router.get("/songs/{song_id}/tab")
def song_tab(
    s: S,
    song_id: str,
    steady: bool = True,
    reading: TabReading = "combined",
    corrected: bool = True,
) -> TabAnalysis | None:
    """Needs beats, separated instruments and Guitab. None until all three are there."""
    return s.store.tab(s.library.get(song_id), steady, reading, corrected)


@router.get("/songs/{song_id}/original")
def song_original(s: S, song_id: str) -> OriginalTab | None:
    """The real tab, if this recording belongs to GuitarSet. Needs no analysis."""
    song = s.library.get(song_id)
    return s.store.originals.of(song, s.library.audio_path(song.id))


@router.put("/songs/{song_id}/corrections")
def correct_tab(
    s: S,
    song_id: str,
    body: CorrectionsUpdate,
    steady: bool = True,
    reading: TabReading = "combined",
) -> TabAnalysis | None:
    """Replaces all corrections of a song, and answers with the tab that follows."""
    song = s.library.get(song_id)
    s.store.corrections.save(song.id, body.corrections)
    return s.store.tab(song, steady, reading)


@router.get("/songs/{song_id}/strums")
def song_strums(s: S, song_id: str, steady: bool = True) -> StrumAnalysis | None:
    """Needs everything a tab needs, and the strumming model."""
    return s.store.strums(s.library.get(song_id), steady)


@router.get("/songs/{song_id}/stems")
def song_stems(s: S, song_id: str) -> StemAnalysis | None:
    return s.store.stems(s.library.get(song_id).id)


@router.get("/songs/{song_id}/stems/{name}/audio")
def stem_audio(s: S, song_id: str, name: StemName) -> FileResponse:
    """For "other", everything that is not in a named stem."""
    filename = "rest.flac" if name == "other" else f"{name}.flac"
    return send_file(s.store.stemsend_file(song_id, filename), "audio/flac")


@router.get("/songs/{song_id}/stems/guitar/peaks")
def guitar_peaks(s: S, song_id: str) -> FileResponse:
    """Like the peaks of the recording, for the guitar alone."""
    return send_file(s.store.stemsend_file(song_id, "guitar.i8"), "application/octet-stream")


# Job routes are async so they run on the event loop that owns the queue.
