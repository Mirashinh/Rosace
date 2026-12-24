# GuitarAI

Practice guitar with your own recordings. Import a song, slow it down without changing its
pitch, loop the hard parts, and follow beats, bars and chords detected by AI on your Mac.

Everything runs locally. Recordings are never uploaded.

## Start

Needs an Apple Silicon Mac with [Homebrew](https://brew.sh).

```bash
brew install uv node ffmpeg
```

```bash
./run.sh
```

The first start installs project-local dependencies (PyTorch is the largest). The app then
opens at http://127.0.0.1:8321. Stop it with Ctrl+C. The first analysis downloads 45 MB of
models; after that, everything works offline.

## Use

- Import with the button, or drop MP3, WAV, FLAC or M4A files on the window.
- Press **Analyze recording** to find beats, bars and chords.
- Drag across the waveform or across bars to loop them. Drag the ruler to scrub.
- Settings lists all keyboard shortcuts.

Chord recognition makes mistakes, mostly on sevenths, suspensions and inversions. **Raw**
shows exactly what the model heard; **Light** and **Standard** merge very short chords.

## Where things are

| Path | Contents |
|---|---|
| `data/library` | Imported recordings: original, decoded audio and waveform |
| `data/analysis` | Raw model predictions |
| `data/guitar_ai.db` | Library and analysis metadata |
| `weights/` | Model weights |

None of this enters Git. Documentation: [architecture](docs/architecture.md),
[decisions](docs/decisions.md), [models](docs/model_registry.md),
[measurements](docs/benchmarks.md), [roadmap](ROADMAP.md).

## Licences

The two installed models come from MIT-licensed repositories. Some models planned for later
(Guitab, MuScriptor) have non-commercial weights; see the [registry](docs/model_registry.md).
