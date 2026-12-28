<p align="center"><img src="frontend/public/icon.svg" width="80" alt=""></p>
<h1 align="center">Rosace</h1>
<p align="center">Local music analysis and guitar practice for Mac and iPhone.</p>

Rosace turns an imported recording into a timed chord chart and a first draft of guitar tablature. The Mac app
runs audio analysis locally, then lets a guitarist slow down, loop a passage, or isolate instruments. The
paired SwiftUI app saves opened songs for offline practice.

![Rosace showing a timed chord chart on the Mac](docs/images/chords.jpg)

[Download for Apple silicon Macs](https://github.com/Mirashinh/Rosace/releases/latest/download/Rosace-macOS-arm64.zip) ·
[User guide](docs/guide.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md)

## Features

| Workflow | Capabilities |
| --- | --- |
| Chord analysis | Synchronized chords, beats, tempo changes, and bar boundaries, with up to 170 chord types. |
| Practice | Pitch-preserving playback from 25% to 150%, loops, metronome, capo, and synchronized video. |
| Instrument separation | Six tracks with independent mixer controls. |
| Tablature | Model-generated draft, manual editing, and Guitar Pro export. |
| iPhone | Read-only pairing with the Mac library and offline playback of saved songs. |

<details>
<summary>Tablature and iPhone previews</summary>

![Generated tablature in the Mac app](docs/images/tab.jpg)

<p>
  <img src="ios/screenshots/song-large-light.png" width="220" alt="Rosace chord view on iPhone">
  <img src="ios/screenshots/song-loop-large-dark.png" width="220" alt="Rosace loop controls on iPhone">
</p>

</details>

## Engineering

- **Mac interface.** React and TypeScript render the chart and player. A WebAssembly stretch processor uses a shared audio clock so the mixer, metronome, and timeline stay aligned.
- **Analysis pipeline.** FastAPI coordinates PyTorch models in separate processes. SQLite indexes the library and model runs. Files hold raw predictions and cached artifacts. Cache keys include the audio, model version, checkpoint, settings, and upstream result.
- **Model output and editing.** Raw predictions remain available when display rules change. The app applies chord simplification, bar assembly, and tablature corrections downstream.
- **Local access.** The launcher authorizes one private browser session. The paired phone uses a separate, read-only interface. [Security model](SECURITY.md) · [Privacy](PRIVACY.md)

### Validation

| Check | Recorded result |
| --- | --- |
| ChordMini adapter parity | 853 of 853 frames matched the reference implementation. |
| Recording identification | 360 of 360 GuitarSet clips were identified in the recorded evaluation. |
| Tablature on a controlled mix | With guitar 3 dB below the rest of the mix, the combined transcription scored 0.89 note F1 with Demucs and 0.94 with the comparison separator. |

These measurements cover specific test sets. Chord and tablature accuracy on commercial recordings is
unmeasured. [Benchmark methodology](docs/benchmarks.md) · [Architecture decisions](docs/decisions.md)

## Run on Mac

Unzip the [Mac download](https://github.com/Mirashinh/Rosace/releases/latest/download/Rosace-macOS-arm64.zip)
and open `Rosace.command`. An Apple silicon Mac and [Homebrew](https://brew.sh) are required. The first
launch installs dependencies, and the first analysis downloads model weights. For a sample recording, see
[GuitarSet](https://zenodo.org/records/3371780).

### Run from source

From the repository root on an Apple silicon Mac:

```bash
brew install uv node ffmpeg
./run.sh
```

## Development checks

Run these commands independently from the repository root:

```bash
(cd backend && uv run pytest -m "not model" && uv run ruff check .)
(cd frontend && npm ci && npm test && npm run build)
(cd ios/RosaceKit && swift test)
```

Model integration tests also run when the required checkpoints are available.

## Licence

The source code is [MIT-licensed](LICENSE). Model weights and datasets have their own terms.
[Model registry](docs/model_registry.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)
