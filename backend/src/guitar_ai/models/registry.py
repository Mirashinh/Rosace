"""Catalogue of installed models. Importing this file must stay cheap: no torch."""

from __future__ import annotations

from importlib import import_module

from .base import AnalysisKind, ModelSpec, WeightFile

_CHORDMINI_COMMIT = "aa6e3a8d7b017f082fd2aaff9329d5c26af49c03"

# The first model of each kind is the default, and the interface lists them in this order.
MODELS: dict[str, ModelSpec] = {
    spec.id: spec
    for spec in [
        ModelSpec(
            id="beat-this-small0",
            kind="beats",
            name="Beat This! small",
            description="Beats and downbeats, without assuming a steady tempo or 4/4.",
            adapter="guitar_ai.models.beat_this:BeatThisTracker",
            version="1.1.0",
            adapter_version=1,
            weights=WeightFile(
                url="https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/small0.ckpt",
                filename="beat_this-small0.ckpt",
                sha256="6074be2c4d490c5f6101fcc374a1ec72ae93456e23bb6019783b849f5dc7d47b",
                size_bytes=8_451_101,
            ),
            code_license="MIT",
            weights_license="MIT",
            homepage="https://github.com/CPJKU/beat_this",
            device="cpu",
        ),
        ModelSpec(
            id="beat-this-final0",
            kind="beats",
            name="Beat This! large",
            description="Slower. Worth trying when the bars look wrong; not better on every song.",
            adapter="guitar_ai.models.beat_this:BeatThisTracker",
            version="1.1.0",
            adapter_version=1,
            weights=WeightFile(
                url="https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
                filename="beat_this-final0.ckpt",
                sha256="8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331",
                size_bytes=81_058_141,
            ),
            code_license="MIT",
            weights_license="MIT",
            homepage="https://github.com/CPJKU/beat_this",
            device="cpu",
        ),
        ModelSpec(
            id="chordmini-btc-cl",
            kind="chords",
            name="ChordMini BTC-CL",
            description="170 chord classes: 14 qualities on 12 roots, plus no-chord.",
            adapter="guitar_ai.models.chordmini:ChordMiniRecognizer",
            version=_CHORDMINI_COMMIT[:7],
            adapter_version=1,
            weights=WeightFile(
                url="https://raw.githubusercontent.com/ptnghia-j/ChordMini/"
                f"{_CHORDMINI_COMMIT}/checkpoints/btc_model_best.pth",
                filename="chordmini-btc-cl.pth",
                sha256="e0a12ca6d881f81e01dfb459b4836ec7dac8d8f87b0170a412b5807256b3a1fc",
                size_bytes=35_942_692,
            ),
            code_license="MIT",
            weights_license="MIT repository (checkpoint not named explicitly)",
            homepage="https://github.com/ptnghia-j/ChordMini",
            device="cpu",
        ),
    ]
}

DEFAULT_MODEL: dict[AnalysisKind, str] = {
    kind: next(spec.id for spec in MODELS.values() if spec.kind == kind)
    for kind in ("beats", "chords")
}


def get_spec(model_id: str) -> ModelSpec:
    try:
        return MODELS[model_id]
    except KeyError:
        raise LookupError(f"Unknown model: {model_id}") from None


def create_adapter(spec: ModelSpec):
    module, _, name = spec.adapter.partition(":")
    return getattr(import_module(module), name)()
