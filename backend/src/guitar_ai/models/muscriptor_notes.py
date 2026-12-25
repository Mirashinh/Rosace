"""MuScriptor (Kyutai, Mirelo): notes of any instrument. Here it listens for guitars only."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from muscriptor.events import NoteEndEvent, NoteStartEvent, ProgressEvent
from muscriptor.transcription_model import TranscriptionModel

from .base import ProgressFn, RawNotes

GUITARS = ["acoustic_guitar", "clean_electric_guitar", "distorted_electric_guitar"]


class MuScriptorTranscriber:
    def load(self, weights: Path, device: str) -> None:
        # It reads the model size from the file name, "muscriptor-medium".
        self._model = TranscriptionModel.load_model(weights, device=device)

    def predict(self, audio: Path, progress: ProgressFn) -> RawNotes:
        notes: dict[int, list] = {}
        for event in self._model.transcribe(audio, instruments=GUITARS):
            if isinstance(event, NoteStartEvent):
                # An end always follows; this is only a safe start value.
                notes[event.index] = [event.pitch, event.start_time, event.start_time]
                notes[event.index].append(GUITARS.index(event.instrument))
            elif isinstance(event, NoteEndEvent):
                notes[event.start_event_index][2] = event.end_time
            elif isinstance(event, ProgressEvent):
                progress("Listening for guitar notes", event.completed / max(event.total, 1))
        table = np.array(sorted(notes.values(), key=lambda n: (n[1], n[0])), dtype=np.float64)
        pitch, onset, offset, instrument = table.reshape(-1, 4).T
        return RawNotes(
            pitch.astype(np.int16), onset, offset, extras={"instrument": instrument.astype(np.int8)}
        )
