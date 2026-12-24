"""Runs one model on one recording, in its own process.

A separate process means that memory is returned to macOS when it exits, a crash
inside a neural network cannot take the app down, and cancelling is a clean kill.

Protocol: one JSON request on stdin, then JSON lines on stdout.
"""

from __future__ import annotations

import json
import os
import resource
import sys
import time
import traceback
from pathlib import Path

import soundfile as sf

from ..models.registry import create_adapter, get_spec
from ..models.weights import WeightsError, ensure_weights
from .store import save_raw


def main() -> int:
    # Libraries sometimes print. Keep the real stdout for the protocol only.
    channel = os.fdopen(os.dup(1), "w", buffering=1)
    os.dup2(2, 1)

    def emit(event: str, **data) -> None:
        channel.write(json.dumps({"event": event, **data}) + "\n")

    def progress(stage: str, fraction: float | None) -> None:
        emit("progress", stage=stage, fraction=fraction)

    request = json.loads(sys.stdin.readline())
    spec = get_spec(request["model_id"])
    audio, folder = Path(request["audio"]), Path(request["folder"])
    try:
        weights = ensure_weights(spec, Path(request["weights_dir"]), request["offline"], progress)
        progress("Loading model", None)
        started = time.perf_counter()
        adapter = create_adapter(spec)
        adapter.load(weights, spec.device)
        loaded = time.perf_counter()
        raw = adapter.predict(audio, progress)
        finished = time.perf_counter()
        progress("Saving", None)
        save_raw(folder, raw, audio)
    except WeightsError as error:
        emit("error", message=str(error))
        return 1
    except Exception as error:
        traceback.print_exc()  # goes to the app's log
        emit("error", message=f"{spec.name} failed: {type(error).__name__}: {error}")
        return 1
    emit(
        "done",
        audio_seconds=sf.info(audio).duration,
        load_seconds=loaded - started,
        process_seconds=finished - loaded,
        # macOS reports bytes here (Linux reports kilobytes)
        peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
