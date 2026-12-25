"""Beat This! (CPJKU, ISMIR 2024): beat and downbeat tracking."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from beat_this.inference import Audio2Frames, aggregate_prediction, split_piece
from beat_this.model.postprocessor import Postprocessor

from .base import ProgressFn, RawBeats, load_mono

SAMPLE_RATE = 22050
FRAMES_PER_SECOND = 50
CHUNK, BORDER = 1500, 6  # 30 s windows, as in the official inference code


class BeatThisTracker:
    def load(self, weights: Path, device: str) -> None:
        # Upstream loads local files with weights_only=True, so no code can run.
        self._frames = Audio2Frames(checkpoint_path=str(weights), device=device)
        self._postprocess = Postprocessor(type="minimal", fps=FRAMES_PER_SECOND)

    def predict(self, audio: Path, progress: ProgressFn) -> RawBeats:
        progress("Preparing audio", None)
        samples = load_mono(audio, SAMPLE_RATE)

        with torch.inference_mode():
            spect = self._frames.signal2spect(samples, SAMPLE_RATE)
            chunks, starts = split_piece(spect, CHUNK, border_size=BORDER)
            predictions = []
            for i, chunk in enumerate(chunks):
                progress("Tracking beats", i / len(chunks))
                out = self._frames.model(chunk.unsqueeze(0))
                predictions.append({k: out[k][0].float() for k in ("beat", "downbeat")})
            beat, downbeat = aggregate_prediction(
                predictions, starts, spect.shape[0], CHUNK, BORDER, "keep_first", spect.device
            )
            beat, downbeat = beat.cpu(), downbeat.cpu()
            beats, downbeats = self._postprocess(beat, downbeat)
        progress("Tracking beats", 1.0)

        frames = np.clip(np.round(beats * FRAMES_PER_SECOND).astype(int), 0, len(beat) - 1)
        probability = torch.sigmoid(beat).numpy()
        return RawBeats(
            beats=np.asarray(beats, dtype=np.float64),
            downbeats=np.asarray(downbeats, dtype=np.float64),
            beat_confidence=probability[frames] if len(frames) else np.zeros(0),
            extras={
                "beat_logits": beat.numpy().astype(np.float32),
                "downbeat_logits": downbeat.numpy().astype(np.float32),
            },
        )
