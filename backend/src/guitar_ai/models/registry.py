"""Catalogue of installed models. Importing this file must stay cheap: no torch."""

from __future__ import annotations

from importlib import import_module

from .base import AnalysisKind, ModelSpec, WeightFile

_CHORDMINI_COMMIT = "aa6e3a8d7b017f082fd2aaff9329d5c26af49c03"
_DEMUCS_WEIGHTS_COMMIT = "3c5ee475be622df764938de97e4281a7b07ffa58"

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
        ModelSpec(
            id="demucs-htdemucs-6s",
            kind="stems",
            name="Demucs 6 stems",
            description="Vocals, guitar, bass, drums, piano and the rest. All guitars together:"
            " lead and rhythm are not separated. Piano is its weak point.",
            adapter="guitar_ai.models.demucs_6s:DemucsSeparator",
            version="4.1.0",
            adapter_version=1,
            weights=WeightFile(
                url="https://huggingface.co/adefossez/HTDemucs-6s/resolve/"
                f"{_DEMUCS_WEIGHTS_COMMIT}/5c90dfd2.safetensors",
                filename="demucs-htdemucs_6s.safetensors",
                sha256="d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411",
                size_bytes=54_885_744,
            ),
            code_license="MIT",
            weights_license="Not stated; the author believes non-commercial (CC BY-NC)",
            homepage="https://github.com/adefossez/demucs",
            device="mps",
            config={"shifts": 0, "overlap": 0.25},
        ),
    ]
}

DEFAULT_MODEL: dict[AnalysisKind, str] = {
    kind: next(spec.id for spec in MODELS.values() if spec.kind == kind)
    for kind in ("beats", "chords", "stems")
}


def get_spec(model_id: str) -> ModelSpec:
    try:
        return MODELS[model_id]
    except KeyError:
        raise LookupError(f"Unknown model: {model_id}") from None


def create_adapter(spec: ModelSpec):
    module, _, name = spec.adapter.partition(":")
    return getattr(import_module(module), name)()
