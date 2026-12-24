# GuitarAI

Practice guitar with your own recordings. Import a song, slow it down without changing its
pitch, loop the hard parts, and follow beats, bars and chords detected by AI on your Mac.

Everything runs locally. Recordings are never uploaded. The internet is used only to download
models once, and when you paste a YouTube link.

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
models; after that, everything except YouTube links works offline.

## Use

- Import with the button, or drop MP3, WAV, FLAC, M4A or MP4 files on the window.
- Or paste a YouTube link. The video is downloaded once (up to 720p, 30 minutes) and then works
  offline. Only import videos you have the right to use: downloading is generally against
  YouTube's terms, and copyright still applies.
- A video plays in time with the sound, chords and bars, also when slowed down or looped.
  Click it to play or pause; **V** makes it larger.
- Press **Analyze recording** to find beats, bars and chords.
- Drag across the waveform or across bars to loop them. Drag the ruler to scrub.
- Press **Separate** to split a recording into guitar, vocals, bass, drums, piano and the rest.
  Then hear the guitar alone, or play along without it. All guitars stay together: lead and
  rhythm are not separated. Traces of other instruments remain, most of all in the piano.
- Settings lists all keyboard shortcuts.

Chord recognition makes mistakes, mostly on sevenths, suspensions and inversions. The
**Simple** and **Beginner** levels show fewer, easier chords.

## Where things are

| Path | Contents |
|---|---|
| `data/library` | Imported recordings: original, decoded audio, waveform and silent video |
| `data/analysis` | Raw model predictions |
| `data/guitar_ai.db` | Library and analysis metadata |
| `weights/` | Model weights |

None of this enters Git. Documentation: [architecture](docs/architecture.md),
[decisions](docs/decisions.md), [models](docs/model_registry.md),
[measurements](docs/benchmarks.md), [roadmap](ROADMAP.md).

## If YouTube links stop working

YouTube changes often. Update the downloader, then restart GuitarAI:

```bash
uv lock --project backend --upgrade-package yt-dlp
```

## Licences

Beat This! and ChordMini come from MIT-licensed repositories. The code of Demucs is MIT, but its
author believes the weights are for non-commercial use only. Some models planned for later
(Guitab, MuScriptor) have non-commercial weights; see the [registry](docs/model_registry.md).
