"""Downloading and verifying model weights."""

from __future__ import annotations

import hashlib
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .base import ModelSpec, ProgressFn


class WeightsError(Exception):
    """Weights are unavailable; worded for the person using the app."""


def is_installed(spec: ModelSpec, weights_dir: Path) -> bool:
    """A cheap check for display. The worker verifies the hash before loading."""
    path = weights_dir / spec.weights.filename
    return path.exists() and path.stat().st_size == spec.weights.size_bytes


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def ensure_weights(spec: ModelSpec, weights_dir: Path, offline: bool, progress: ProgressFn) -> Path:
    target = weights_dir / spec.weights.filename
    if target.exists() and _sha256(target) == spec.weights.sha256:
        return target

    damaged = target.exists()
    if offline:
        state = "damaged" if damaged else "not downloaded yet"
        raise WeightsError(f"{spec.name} is {state}, and downloads are turned off.")

    if spec.manual_page:
        raise WeightsError(
            f"{spec.name} needs one step from you. Accept its licence at {spec.manual_page},"
            f" download model.safetensors there, and save it as weights/{spec.weights.filename}."
        )

    if not spec.weights.url:
        raise WeightsError(f"{spec.name} is not part of Rosace, because its licence is unknown.")

    partial = target.with_name(f"{target.name}.{uuid.uuid4().hex[:8]}.part")
    try:
        request = urllib.request.Request(spec.weights.url, headers={"User-Agent": "python-urllib"})
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as out:
            done = 0
            while chunk := response.read(1 << 18):
                out.write(chunk)
                done += len(chunk)
                progress("Downloading model", min(done / spec.weights.size_bytes, 1.0))
        if _sha256(partial) != spec.weights.sha256:
            raise WeightsError(
                f"The {spec.name} download does not match the expected file, so it was discarded."
            )
        partial.replace(target)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise WeightsError(
            f"{spec.name} could not be downloaded. Check your connection and try again."
        ) from error
    finally:
        partial.unlink(missing_ok=True)
    return target
