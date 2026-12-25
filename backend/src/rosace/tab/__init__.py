"""From raw guitar predictions to a tab somebody can read and play.

A view: the stored predictions are never changed. The steps, each in its own module:

1. ``hearing``: which notes there are;
2. ``rhythm``: which of them one stroke of the hand sounds, and where in the bar;
3. ``fingering``: strings and frets;
4. ``writing``: note values, ties and rests.

``corrections`` puts in what the owner knows better. ``originals`` has the measured tabs of
GuitarSet. The tuning and the capo are the owner's choice, or guessed. They only decide where a
note is played.
"""

from __future__ import annotations

import numpy as np

from ..models.base import RawNotes, RawTab
from ..schemas import Measure, TuningChoice
from .fingering import choose_positions
from .hearing import combine, find_neck
from .parts import Arrangement
from .rhythm import quantize
from .writing import Tab, write_tab

__all__ = ["Arrangement", "Tab", "arrange", "build_tab", "write_tab"]


def arrange(
    tab: RawTab,
    other: RawNotes | None,
    measures: list[Measure],
    beats: np.ndarray,
    clean: bool = True,
    tuning: TuningChoice = "auto",
    capo: int = 0,
) -> Arrangement:
    """``clean``: whether the guitar was isolated well enough to trust a single model.

    Without ``other`` this is what Guitab hears: its notes, on its strings.
    """
    neck = find_neck(other, tuning, capo)
    groups, outside = quantize(combine(tab, other, neck, clean, beats), measures, beats)
    unplayable = choose_positions(groups, tab, neck)
    return Arrangement(groups, outside + unplayable, neck)


def build_tab(
    tab: RawTab,
    other: RawNotes | None,
    measures: list[Measure],
    beats: np.ndarray,
    clean: bool = True,
    tuning: TuningChoice = "auto",
    capo: int = 0,
) -> Tab:
    return write_tab(arrange(tab, other, measures, beats, clean, tuning, capo), measures, beats)
