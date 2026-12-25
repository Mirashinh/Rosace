"""Catalogue of installed models. Importing this file must stay cheap: no torch."""

from __future__ import annotations

from importlib import import_module

from .base import AnalysisKind, ModelSpec, WeightFile

_CHORDMINI_COMMIT = "aa6e3a8d7b017f082fd2aaff9329d5c26af49c03"
_ROFORMER_WEIGHTS_COMMIT = "a443a2985534b3bc815ef54a5d446c6a0390f974"
_GUITAB_COMMIT = "b2537dcd1ad68fa2c1cde35496a353b0a33081d6"
_GUITAB_WEIGHTS_COMMIT = "883d88c9f134ca8a0db3659fc26656fd027407eb"
_MUSCRIPTOR_WEIGHTS_COMMIT = "f32236969308476e01fd3aae67357de5feb05a2d"
_KLANGIO_COMMIT = "929e403f3256b055c1eea27064ae39f36905359e"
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
        ModelSpec(
            id="bs-roformer-sw",
            kind="stems",
            name="BS-RoFormer SW",
            description="A cleaner guitar and better tabs than Demucs, but several times slower."
            " Its licence is unclear: for private use only.",
            adapter="guitar_ai.models.roformer:RoformerSeparator",
            version="fixed",
            adapter_version=1,
            weights=WeightFile(
                url="https://huggingface.co/enerjazzer/BS-ROFO-SW-Fixed/resolve/"
                f"{_ROFORMER_WEIGHTS_COMMIT}/BS-Rofo-SW-Fixed.ckpt",
                filename="bs-roformer-sw.ckpt",
                sha256="24e7d35ee9c64415673d3fd33e06a67cac2c103c5df6267ba1576459c775916e",
                size_bytes=699_412_152,
            ),
            code_license="MIT",
            weights_license="Unknown; the original author's page no longer exists",
            homepage="https://github.com/ZFTurbo/Music-Source-Separation-Training",
            device="mps",
            config={"overlap": 0.5, "precision": "float16"},
        ),
        ModelSpec(
            id="guitab-e25",
            kind="tab",
            name="Guitab E25",
            description="Strings and frets of one guitar in standard tuning.",
            adapter="guitar_ai.models.guitab.adapter:GuitabTranscriber",
            version=_GUITAB_COMMIT[:7],
            adapter_version=1,
            weights=WeightFile(
                url="https://huggingface.co/danmor/guitab/resolve/"
                f"{_GUITAB_WEIGHTS_COMMIT}/guitab_e25.safetensors",
                filename="guitab_e25.safetensors",
                sha256="9b25c6361062e6b40e4d5bb0122141b73e5e1fa82bfd850fb18575e4f3089076",
                size_bytes=24_776_472,
            ),
            code_license="MIT",
            weights_license="CC BY-NC-SA 4.0 (non-commercial)",
            homepage="https://github.com/DanieleMorotti/guitab",
            device="mps",
            listens_to="guitar",
        ),
        ModelSpec(
            id="muscriptor-medium",
            kind="notes",
            name="MuScriptor Medium",
            description="Checks the guitar notes a second time. No strings or frets.",
            adapter="guitar_ai.models.muscriptor_notes:MuScriptorTranscriber",
            version="0.4.0",
            adapter_version=1,
            weights=WeightFile(
                url="https://huggingface.co/MuScriptor/muscriptor-medium/resolve/"
                f"{_MUSCRIPTOR_WEIGHTS_COMMIT}/model.safetensors",
                filename="muscriptor-medium.safetensors",
                sha256="ac80adbdf85d87231735fd948af7013441c0afced316c4e9067fd5d8a7fb97ec",
                size_bytes=1_228_144_472,
            ),
            code_license="MIT",
            weights_license="CC BY-NC 4.0 (non-commercial)",
            homepage="https://github.com/muscriptor/muscriptor",
            device="mps",
            listens_to="guitar",
            manual_page="https://huggingface.co/MuScriptor/muscriptor-medium",
        ),
        ModelSpec(
            id="klangio-strumming",
            kind="strums",
            name="Klangio Strumming",
            description="Down and up strokes. Made for one strummed acoustic guitar. It also"
            " reports strokes where a guitar is picked, so those passages are left out.",
            adapter="guitar_ai.models.klangio:KlangioStrums",
            version=_KLANGIO_COMMIT[:7],
            adapter_version=1,
            weights=WeightFile(
                # The file is in Git LFS, which this address serves directly.
                url="https://media.githubusercontent.com/media/Klangio/guitar-strumming-transcription/"
                f"{_KLANGIO_COMMIT}/checkpoints/wc/step%3D19000-f1%3D0.8225.ckpt",
                filename="klangio-strumming.ckpt",
                sha256="80297850d7d2150093d5ae2bcb090466566ad24fa835a5c1e67f16ca38a3ea44",
                size_bytes=134_344_202,
            ),
            code_license="Apache 2.0",
            weights_license="Apache 2.0",
            homepage="https://github.com/Klangio/guitar-strumming-transcription",
            device="cpu",
            listens_to="guitar",
        ),
    ]
}

DEFAULT_MODEL: dict[AnalysisKind, str] = {
    kind: next(spec.id for spec in MODELS.values() if spec.kind == kind)
    for kind in ("beats", "chords", "stems", "tab", "notes", "strums")
}

# Results that belong to one separation, and change or disappear with it.
MADE_FROM_GUITAR: tuple[AnalysisKind, ...] = tuple(
    kind for kind, model in DEFAULT_MODEL.items() if MODELS[model].listens_to == "guitar"
)


def get_spec(model_id: str) -> ModelSpec:
    try:
        return MODELS[model_id]
    except KeyError:
        raise LookupError(f"Unknown model: {model_id}") from None


def create_adapter(spec: ModelSpec):
    module, _, name = spec.adapter.partition(":")
    return getattr(import_module(module), name)()
