"""What a tab is made of, before it is written as bars."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models.guitab.vendor.notes import OPEN_PITCH, STRINGS
from ..schemas import ReviewMark, TuningName

STANDARD = OPEN_PITCH
LOWERED: dict[TuningName, tuple[int, ...]] = {  # semitones below standard, high E first
    "standard": (0, 0, 0, 0, 0, 0),
    "drop_d": (0, 0, 0, 0, 0, 2),
    "half_down": (1, 1, 1, 1, 1, 1),
    "whole_down": (2, 2, 2, 2, 2, 2),
    "dadgad": (2, 2, 0, 0, 0, 2),
    "open_g": (2, 0, 0, 0, 2, 2),
    "open_d": (2, 2, 1, 0, 0, 2),
}
HIGHEST_FRET = 19
TICKS = 24  # per beat
CHORD = 3  # notes; fewer are plucked rather than strummed


@dataclass(frozen=True)
class Heard:
    pitch: int
    onset: float
    offset: float
    sure: bool | None  # heard by both models; None when only one model listened
    string: int | None = None  # where Guitab hears it
    review: ReviewMark | None = None  # what an AI review did to it
    correction: int | None = None  # which correction by the owner put it here
    struck: float | None = None  # when this very string was struck, if a model can tell


@dataclass(frozen=True)
class Neck:
    """How the guitar is set up. Frets are counted from the capo, as guitarists do."""

    name: TuningName = "standard"
    capo: int = 0

    def tuned(self, string: int) -> int:
        """The open string without capo."""
        return STANDARD[string] - LOWERED[self.name][string - 1]

    @property
    def lowest(self) -> int:
        return min(self.tuned(string) for string in STRINGS) + self.capo

    def fret(self, pitch: int, string: int) -> int | None:
        fret = pitch - self.tuned(string) - self.capo
        return fret if 0 <= fret <= HIGHEST_FRET - self.capo else None


@dataclass
class Group:
    """Notes struck together."""

    bar: int
    tick: int  # from the start of the bar
    notes: list[Heard]
    positions: list[tuple[int, int]] = field(default_factory=list)  # (string, fret)


@dataclass(frozen=True)
class Arrangement:
    """Which notes, when and where on the neck, before they are written as bars."""

    groups: list[Group]
    left_out: int
    neck: Neck
