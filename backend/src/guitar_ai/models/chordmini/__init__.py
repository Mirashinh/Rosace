"""ChordMini BTC-CL (Phan et al., 2026): 170-class chord recognition.

The upstream repository is a research codebase rather than an installable
package, so its network definition is vendored under ``vendor/`` and the
inference pipeline is reimplemented here.
"""

from __future__ import annotations

from pathlib import Path

import librosa
import numpy as np
import torch

from ..base import ProgressFn, RawChords, load_mono
from .vendor.btc_model import BTC_model

SAMPLE_RATE = 22050
HOP = 2048
WINDOW = 108  # frames per network input, about 10 s
STRIDE = 54  # 50 % overlap, the author's recommended setting
BATCH = 16

PITCHES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
QUALITIES = [
    "min", "maj", "dim", "aug", "min6", "maj6", "min7",
    "minmaj7", "maj7", "7", "dim7", "hdim7", "sus2", "sus4",
]  # fmt: skip
LABELS = [f"{root}:{quality}" for root in PITCHES for quality in QUALITIES] + ["X", "N"]


class ChordMiniRecognizer:
    def load(self, weights: Path, device: str) -> None:
        checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
        self._check_vocabulary(checkpoint["idx_to_chord"])
        stats = checkpoint["normalization"]
        self._mean, self._std = float(stats["mean"]), float(stats["std"])
        self._device = torch.device(device)
        model = BTC_model({"num_chords": len(LABELS), "seq_len": WINDOW})
        model.load_state_dict(checkpoint["model_state_dict"], strict=True)
        self._model = model.to(self._device).eval()

    @staticmethod
    def _check_vocabulary(idx_to_chord: dict) -> None:
        """A silently shuffled vocabulary would give confident nonsense."""
        for index, label in enumerate(LABELS):
            theirs = idx_to_chord[index]
            if theirs not in (label, label.removesuffix(":maj")):
                raise ValueError(f"Unexpected chord vocabulary: {index} is {theirs}, not {label}")

    def features(self, samples: np.ndarray) -> np.ndarray:
        """Log constant-Q spectrogram: 6 octaves from C1, 24 bins per octave."""
        cqt = librosa.cqt(
            samples,
            sr=SAMPLE_RATE,
            hop_length=HOP,
            fmin=librosa.note_to_hz("C1"),
            n_bins=144,
            bins_per_octave=24,
        )
        return np.log(np.abs(cqt) + 1e-6).T.astype(np.float32)

    def predict(self, audio: Path, progress: ProgressFn) -> RawChords:
        progress("Preparing audio", None)
        samples = load_mono(audio, SAMPLE_RATE)
        features = self.features(samples)
        frames = len(features)

        padded = np.pad(features, ((0, -frames % WINDOW), (0, 0)))
        padded = (padded - self._mean) / (self._std + 1e-8)
        starts = [s for s in range(0, len(padded) - WINDOW + 1, STRIDE) if s < frames]

        total = np.zeros((frames, len(LABELS)), dtype=np.float32)
        votes = np.zeros((frames, 1), dtype=np.float32)
        with torch.inference_mode():
            for b in range(0, len(starts), BATCH):
                progress("Recognizing chords", b / len(starts))
                group = starts[b : b + BATCH]
                batch = np.stack([padded[s : s + WINDOW] for s in group]).astype(np.float32)
                logits = self._model(torch.from_numpy(batch).to(self._device)).cpu().numpy()
                for start, window in zip(group, logits, strict=True):
                    n = min(WINDOW, frames - start)
                    total[start : start + n] += window[:n]
                    votes[start : start + n] += 1
        progress("Recognizing chords", 1.0)

        return RawChords(
            scores=total / votes,
            labels=LABELS,
            boundaries=self._boundaries(frames, len(samples) / SAMPLE_RATE),
        )

    @staticmethod
    def _boundaries(frames: int, duration: float) -> np.ndarray:
        """librosa centres frame i on i*HOP, so frame i covers half a hop either side."""
        edges = (np.arange(frames + 1) - 0.5) * HOP / SAMPLE_RATE
        edges[0], edges[-1] = 0.0, duration
        return np.clip(edges, 0.0, duration)
