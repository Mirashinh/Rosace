"""The separated guitar as a picture that a person, or a model, can read notes from.

Time runs to the right and pitch upwards, one row per semitone, with names on both sides. This is
what the review sees instead of the sound, so the axes have to be exact: ``x`` and ``y`` place
both the drawing and its labels.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

RATE = 22050
HOP = 128  # samples: 6 ms
PARTS = 3  # rows calculated per semitone
ROW = 12  # pixels per semitone
WIDTH = 1500
LEFT, RIGHT, TOP, BOTTOM = 44, 44, 26, 30
RANGE = 36  # dB between white and black
MARGIN = 0.5  # seconds shown before and after the passage
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def pitch_name(midi: int) -> str:
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


@dataclass
class Spectrum:
    """Loudness per pitch over a passage, in dB below its loudest moment."""

    start: float  # seconds in the song of the first column
    lowest: int  # MIDI pitch of the bottom row
    levels: np.ndarray  # (pitches * PARTS, columns), low to high

    @property
    def highest(self) -> int:
        return self.lowest + len(self.levels) // PARTS - 1

    @property
    def end(self) -> float:
        return self.start + self.levels.shape[1] * HOP / RATE

    def shows(self, pitch: int, time: float) -> bool:
        """Whether something stands out at this pitch just after this moment."""
        if not self.lowest < pitch < self.highest:
            return False
        first = max(round((time - self.start) * RATE / HOP), 0)
        window = self.levels[:, first : first + round(0.25 * RATE / HOP)]
        if not window.shape[1]:
            return False

        def level(of: int) -> float:
            row = (of - self.lowest) * PARTS
            return float(window[row : row + PARTS].max(axis=0).mean())

        return level(pitch) > -RANGE + 5 and level(pitch) > max(level(pitch - 1), level(pitch + 1))


def listen(audio: Path, start: float, end: float, lowest: int, highest: int) -> Spectrum:
    """Read a passage of the guitar and measure how loud every pitch is."""
    import librosa  # slow to import, and only needed here
    import soundfile as sf

    with sf.SoundFile(audio) as file:
        first = max(start - MARGIN, 0.0)
        file.seek(min(int(first * file.samplerate), file.frames))
        length = max(int((end + MARGIN - first) * file.samplerate), 1)
        samples = file.read(length, dtype="float32", always_2d=True, fill_value=0.0)
        samples = librosa.resample(samples.mean(axis=1), orig_sr=file.samplerate, target_sr=RATE)
    bottom = lowest - (PARTS // 2) / PARTS

    def measure(window: float, gamma: float) -> np.ndarray:
        transform = librosa.vqt(
            samples,
            sr=RATE,
            hop_length=HOP,
            fmin=librosa.midi_to_hz(bottom),
            n_bins=(highest - lowest + 1) * PARTS,
            bins_per_octave=12 * PARTS,
            filter_scale=window,
            gamma=gamma,
        )
        loud = 20 * np.log10(np.abs(transform) + 1e-7)
        return loud - max(float(loud.max()), -60.0)  # silence stays white

    # A long window tells pitches apart but smears attacks, and a short one the reverse.
    # Only what both show is dark.
    loud = (measure(1.0, 0) + measure(0.35, 15)) / 2
    return Spectrum(first, lowest, np.clip(loud, -RANGE, 0).astype(np.float32))


@dataclass
class Chart:
    """The picture itself, and where things are in it."""

    spectrum: Spectrum
    bars: list[tuple[int, float]]  # number and start
    beats: list[float]
    image: Image.Image = field(init=False)

    def __post_init__(self) -> None:
        self.image = self._draw()

    def x(self, time: float) -> float:
        s = self.spectrum
        return LEFT + (time - s.start) / (s.end - s.start) * (WIDTH - LEFT - RIGHT)

    def y(self, pitch: float) -> float:
        """The middle of a row."""
        return TOP + (self.spectrum.highest - pitch + 0.5) * ROW

    def png(self) -> bytes:
        out = io.BytesIO()
        self.image.save(out, "PNG", optimize=True)
        return out.getvalue()

    def _draw(self) -> Image.Image:
        s = self.spectrum
        rows = s.highest - s.lowest + 1
        shades = ((-s.levels[::-1] / RANGE) * 255).astype(np.uint8)
        music = Image.fromarray(shades).resize(
            (WIDTH - LEFT - RIGHT, rows * ROW), Image.Resampling.BILINEAR
        )
        image = Image.new("RGB", (WIDTH, TOP + rows * ROW + BOTTOM), "white")
        image.paste(music, (LEFT, TOP))
        draw = ImageDraw.Draw(image, "RGBA")
        small, large = ImageFont.load_default(10), ImageFont.load_default(13)
        bottom = TOP + rows * ROW

        for pitch in range(s.lowest, s.highest + 1):
            edge = self.y(pitch) + ROW / 2
            strong = pitch % 12 == 0
            draw.line([(LEFT, edge), (WIDTH - RIGHT, edge)], (0, 90, 200, 110 if strong else 28))
            for x, anchor in ((LEFT - 5, "rm"), (WIDTH - RIGHT + 5, "lm")):
                draw.text((x, self.y(pitch)), pitch_name(pitch), "black", small, anchor=anchor)
        for time in self.beats:
            if s.start <= time <= s.end:
                draw.line([(self.x(time), TOP), (self.x(time), bottom)], (200, 90, 0, 70))
        for number, time in self.bars:
            if s.start <= time <= s.end:
                draw.line([(self.x(time), TOP - 6), (self.x(time), bottom)], (200, 40, 0, 220), 2)
                draw.text((self.x(time) + 4, 4), f"bar {number}", (190, 40, 0), large)
        for second in range(int(np.ceil(s.start)), int(s.end) + 1):
            draw.line([(self.x(second), bottom), (self.x(second), bottom + 6)], "black")
            draw.text((self.x(second), bottom + 8), f"{second} s", "black", large, anchor="mt")
        return image
