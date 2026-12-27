# Rosace

Add a song, see its chords: a local-first app for guitarists, made to be given to friends. Personal,
non-commercial project by a Data Science & AI student who also wants to understand the engineering:
explain significant decisions in plain language. It was called GuitarAI until version 1.0.

**Chords are what the app is for.** They appear without a question. The tab is an option behind its own
tab, models and other readings are folded away under "Advanced". Choose for the user; do not add a setting
where a good default will do.

Full specification: [PROJECT_SPEC.md](PROJECT_SPEC.md). Read the relevant section
when needed; do not load all of it every session. Progress: [ROADMAP.md](ROADMAP.md).

**Current state:** 1.0. The iPhone app is in `ios/` (see ROADMAP.md) and runs on the owner's iPhone. The repository is
meant to be shown to others: keep LICENSE, THIRD_PARTY_NOTICES.md, PRIVACY.md and SECURITY.md true after every change.

## Commands

```bash
./run.sh                                  # build if needed, serve on http://127.0.0.1:8321
./run.sh --dev                            # hot reload on http://127.0.0.1:5173
cd backend && uv run pytest               # add -m "not model" to skip real inference
cd backend && uv run ruff check . && uv run ruff format .
cd frontend && npm test && npm run typecheck
cd ios/RosaceKit && swift test             # with DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
./scripts/package.sh                      # build/Rosace.zip, to give to somebody else
```

Environment: `ROSACE_DATA`, `ROSACE_WEIGHTS` (folders), `ROSACE_OFFLINE=1`
(never download, and no AI review). Point `ROSACE_DATA` at a temporary folder for manual testing, so
the real library is never touched.

## Hardware and constraints

- MacBook Pro M5, 24 GB, Apple Silicon. No CUDA. Python 3.11 through uv.
- Free, offline after the first model download, no accounts, no paid APIs.
- Network use: model downloads, a YouTube link that the user submits, and the AI review below.
- Never upload recordings. The server binds to 127.0.0.1 and refuses other origins.
- **The one exception on the local network, iPhone access** (`backend/src/rosace/phone.py`): a second listener on
  port 8322, only on the Mac's private Wi-Fi or cable address, off by default and after every restart. It is its own
  app with an allowlist (`READABLE`): GET songs, one song, beats, chords, peaks, audio, stems, stem audio, and one
  POST that exchanges a one-time code for a token. All else is 404. Every GET needs a token, of which SQLite only has a
  hash. Plain HTTP: the interface says so. Never add a route that changes something, and never log codes or tokens.
- **The one exception, the optional AI review** (`backend/src/rosace/review/`), sends the draft notes
  with their bars, chords, tuning and capo, spectrogram pictures and video frames to OpenAI. **Never
  audio**, titles, artists or files. Off by default: only after an official "Continue with ChatGPT"
  sign-in **and** the button for that song, which says what is sent. Official endpoints only; no API
  keys, no `~/.codex`. Tokens stay in the Keychain: never in logs, errors, SQLite or the frontend.
  Off with `ROSACE_OFFLINE=1`. Tests use `tests/fake_openai.py` and never the real service.
- Never commit recordings, weights or generated files (`data/`, `weights/`), names of commercial songs, or an Apple team
  (`ios/Local.xcconfig`). No GPL dependency.
- No model training, Docker, LangChain, MCP or agents without explicit approval.
- Only recordings and videos the user has the right to use. Never use the global Python environment or sudo.

## Architecture rules

- **One canonical FLAC per song**, decoded once by ffmpeg. The player and every model read
  that file. Never feed a model the original file: MP3 decoders disagree about padding.
- **Time is seconds in the canonical file** everywhere. Never frames, ticks or MIDI.
- **Raw predictions are never modified.** Chord levels, measures and tempo are pure functions
  over stored raw output (`music/chords.py`, `measures.py`, `tab.py`, `strums.py`).
- **A tab and strums belong to one separation.** Models with `listens_to="guitar"` read the guitar stem and
  have its key as upstream; changing separator swaps or hides them (`analysis/jobs.py`).
- **An AI review is a list of edits on one exact draft** (`review/edits.py`). It never changes the draft,
  every answer is untrusted, and what a hand cannot play is refused. A changed draft hides it.
- **Corrections by the owner** (`tab/corrections.py`) are seconds and pitches, never places in a draft. They
  come last and must survive any change of the tab. A correction never removes a note on another string.
- **An original tab** (`tab/originals.py`) was measured, not generated. It never mixes with a generated tab.
- **Tuning and capo belong to the song** (SQLite). They never run a model. Frets count from the capo.
- **Database changes need a migration** in `db.py`: existing libraries must open unchanged.
- **alphaTab only draws.** It gets alphaTex (`music/alphatex.ts`); its player stays disabled.
- **Models run in a subprocess**, one at a time (`analysis/worker.py`).
- **Cache keys** cover audio, model, versions, checkpoint, device, config and upstream
  artifacts (`analysis/store.py`). Bump `adapter_version` when adapter output changes.
- **The UI uses only the `AudioEngine` interface** (`frontend/src/audio/engine.ts`). Only
  `store/engine.ts` names an implementation.
- **One clock:** anything that moves uses `useFrame` or `useActiveIndex`. No timers.
- **Video is silent and follows the audio** (`music/video.ts`). Its second 0 is the FLAC's second 0.
- Stems must play through the same stretch node as extra channels, never separate players.
  The player's "other" is the recording minus the five named stems, so a full mix is exact.

- **The iPhone app** (`ios/`) shows and plays, and never analyses. No packages from others. Everything but views is
  in `RosaceKit`. Chord names, shapes, bars and rests are written in TypeScript and again in Swift: after a change run
  `npx vitest run -u`, then `swift test` (decision 46).

## Adding a model

1. Verify repository, weights, licences and dependencies. Record them in `docs/model_registry.md`.
2. Write one adapter in `backend/src/rosace/models/` returning a type from `base.py`. Weights without a licence get
   no download address (`url=None`).
3. Add a `ModelSpec` in `registry.py` with a pinned URL and SHA-256. Keep that file torch-free.
4. Load checkpoints with `weights_only=True` or safetensors. Never unpickle untrusted files.
5. Compare the adapter with the original implementation on the same audio.
6. Measure CPU and MPS including start-up; every run is a new process.
7. If dependencies conflict, give the model its own environment and worker command.

## Honesty rules

- No fake features or data. Unavailable things say so.
- Confidence is `null` when a model gives none. Softmax scores are not calibrated.
- Never assume 4/4 or a steady tempo.
- Test signals prove timing, not musical accuracy. Model agreement is not ground truth.
- Chord diagrams are suggestions from a table, not detected fingerings.

## Conventions

- Python: typed, ruff, 100 columns. Errors shown to people use plain words and say what to do.
- TypeScript: strict. Zustand selectors must return stable references: never build an array
  or object inside `useApp(...)`, or React loops forever.
- Colours come from tokens in `frontend/src/styles/index.css`, light and dark. Rose means "now" or "do this".
- Frontend: `music/` is pure and tested, `store/` has one file per role, `ui/` the controls, `features/` the screens.
- Backend: `music/` and `tab/` are pure functions, `analysis/` runs models and stores results, `api/` serves them.
- Tests cover logic that would fail silently. Test signals live in `backend/tests/signals.py`.
- Small local commits on `main`. Never push unless asked.

## Known traps

- `AVAudioPlayerNode`s started at one *host* time are not sample-aligned; name one *sample* time (`Player.swift`). After
  a pause the engine first reports an old sample time. `ROSACE_SOUND=1 swift test` checks both.
- `signalsmith-stretch`: needs one (unused) input or the idle worklet dies; never pass
  `outputTime`; its own `inputTime` includes latency, so we compute position ourselves.
- librosa stays below 1.0 while the project targets Python 3.11.
- The app process must not import PyTorch. `models/guitab/vendor/notes.py` is NumPy only.
- Klangio reports down strokes for picked notes, with normal scores. Never show it without `strums.py`.
- MuScriptor's weights are gated: never fetch them from a mirror. The user downloads them.
