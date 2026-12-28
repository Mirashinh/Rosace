<p align="center"><img src="frontend/public/icon.svg" width="88" alt=""></p>
<h1 align="center">Rosace</h1>
<p align="center">Add a song, see its chords. A local-first practice app for guitarists, on Mac and iPhone.</p>

![The chords of a song in Rosace on a Mac](docs/images/chords.jpg)

Rosace listens to a recording and shows which chord to play now and which comes next, in time with the music. Slow
the song down, loop the hard part, take the guitar out and play it yourself. Up to six neural networks run on the
Mac itself: recordings are never uploaded.

| | |
|---|---|
| **Chords and beats** | 170 kinds of chords, bars and tempo, without assuming 4/4 or a steady tempo |
| **Practice** | 25 to 150% speed at the same pitch, exact loops, metronome, capo, video in time with the sound |
| **Instruments** | Six separated parts with a mixer: only the guitar, or everyone but the guitar |
| **Tab** | A first draft from two models, an editor with a neck, export for Guitar Pro |
| **iPhone** | A native SwiftUI app that plays songs without the Mac, once they were opened |

<details><summary>The first draft of its tab, as Guitab heard it</summary>

![A generated tab in Rosace](docs/images/tab.jpg)

</details>

<p align="center">
  <img src="ios/screenshots/song-large-light.png" width="240" alt="The iPhone app, light">
  <img src="ios/screenshots/song-loop-large-dark.png" width="240" alt="A loop in the iPhone app, dark">
</p>

## Install on Mac

[Download Rosace for Apple Silicon](https://github.com/Mirashinh/Rosace/releases/latest/download/Rosace-macOS-arm64.zip).
Unzip the archive and double-click `Rosace.command`. The launcher uses [Homebrew](https://brew.sh) to install
its dependencies and opens a private browser session.

## Running from source

Needs a Mac with an Apple chip and [Homebrew](https://brew.sh).

```bash
brew install uv node ffmpeg
```

```bash
./run.sh
```

The first start installs its dependencies inside the project (about 1 GB, mostly PyTorch) and opens
a private session in your browser. The first song downloads 45 MB of models. After that it works offline.

To give Rosace to a friend, share the app package so they can open it on their Mac. Each macOS account has
its own library and launch session.

No song at hand? The pictures above show one from GuitarSet. Any recording of [GuitarSet](https://zenodo.org/records/3371780) is free to use (CC BY 4.0), and Rosace
shows its true tab next to the generated one. How everything works: [guide](docs/guide.md).

## How it is built

```
Browser: React, TypeScript ── /api, events ── Python: FastAPI, SQLite ── one process per model: PyTorch
  one audio clock, WebAssembly                  cache, pure functions       Beat This!, ChordMini, Demucs, ...
                                                      │
iPhone: SwiftUI, AVAudioEngine ── read-only, paired ──┘
```

Decisions worth a look, each with its reasons in [decisions.md](docs/decisions.md):

- **What a model says is never changed.** Raw predictions are stored; bars, chord levels and tabs are pure functions of
  them. A better rule improves every song at once, without running a model again.
- **Results are cached by content:** audio, model, version, checkpoint, settings and everything upstream. Another
  chord model never repeats a separation.
- **One clock.** Everything that moves is calculated from the audio hardware's time, within 1 ms of the sound. Six
  instruments go through one stretch processor, so they cannot drift apart.
- **One process per model.** Memory is freed, a crash stays contained, and cancelling is a kill.
- **Untrusted by default:** model files, recordings, links, websites and AI answers. See [SECURITY.md](SECURITY.md).

[Architecture](docs/architecture.md) · [models](docs/model_registry.md) · [measurements](docs/benchmarks.md) ·
[roadmap](ROADMAP.md)

## What was measured, and what was not

- The ChordMini adapter gives the same answer as the original on 853 of 853 frames.
- On test mixes with a known guitar, the tab model scores a note F1 of 0.83 after Demucs and 0.92 after a cleaner
  separator, [which Rosace may not hand out](docs/decisions.md#47-ready-to-be-shown-to-others). A night of fine-tuning
  added only 1.3%, so [that is not used](docs/decisions.md#37-the-fine-tuned-guitab-is-not-part-of-the-app).
- 360 of 360 GuitarSet clips are recognised by their sound, also as MP3.
- **Not measured:** the accuracy of chords and tabs on commercial songs. There was no correct answer to compare with.
  Expect mistakes, mostly on sevenths, suspensions and inversions, and treat a tab as a draft.

## Test

```bash
cd backend && uv run pytest -m "not model" && uv run ruff check .
cd frontend && npm test && npm run build
cd ios/RosaceKit && swift test
```

Without `-m "not model"` the real networks run too, if their weights are there.

## Privacy, security and licences

- **[Privacy](PRIVACY.md):** no account, no server, no analytics. It lists every moment when the internet is used.
- **[Security](SECURITY.md):** what is protected, what is not, and how to report a problem.
- **Licence:** the code is [MIT](LICENSE). **The models are not**: Guitab, MuScriptor and probably Demucs are for
  non-commercial use only. A commercial product would have to replace them. All of it is listed in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Only add recordings that you have the right to use.
