# Architecture

```
 Browser (React)                              Python (FastAPI, one process)
 ┌────────────────────────────────┐           ┌──────────────────────────────────┐
 │ features/   the screens        │   /api    │ api/         thin routes         │
 │ store/      state, by role     │ ────────► │ library.py   import, songs       │
 │ music/      pure, tested logic │ ◄──────── │ analysis/    queue, cache        │
 │ audio/engine.ts   interface    │ SSE events│ music/ tab/  pure functions      │
 │   └ stretchEngine.ts           │           │ review/      optional AI review  │
 └────────────────────────────────┘           └───────┬──────────────────────────┘
                                                      │ starts, one at a time
                                              ┌───────▼──────────────────────────┐
                                              │ analysis/worker.py  subprocess   │
                                              │   └ models/<adapter>.py          │
                                              └──────────────────────────────────┘
```

## What happens to a song

1. **Import.** The file is hashed (the same recording is never stored twice), checked with
   ffprobe, and decoded once to FLAC. Waveform peaks are computed. The work happens in a
   hidden folder that is renamed at the end, so a failure leaves nothing behind.
   A video also gets `video.mp4`: the picture alone, on the same time line as the FLAC.
   A YouTube link is downloaded first (`youtube.py`), then treated like any other file.
2. **Playback.** The browser decodes that FLAC and gives the samples to one AudioWorklet that
   stretches time without changing pitch.
3. **Analysis.** Each model gets a job. The queue looks for a cached run first. Otherwise a
   worker process reads the same FLAC, reports progress and saves its raw output.
4. **Interpretation.** When the UI asks for beats or chords, pure functions turn raw output
   into measures, tempo and chord events. This takes milliseconds and never runs a model.

## Staying in sync

`PlaybackClock` keeps a short list of segments: "from context time *t*, play from position
*p* at rate *r*, with this loop". The same segments are sent to the audio thread. Position is
then arithmetic on the audio hardware's clock, not a stream of "where are you?" messages.
One animation loop reads it once per frame and updates everything that moves.

The stretch algorithm works on 120 ms blocks, so changes are scheduled slightly ahead and
the display waits for the moment they become audible.

A video follows the same clock. It is silent, and `music/video.ts` compares it with the audio
position on every frame: it speeds up or slows down slightly to close a small gap and jumps
over a large one. The sound never waits for the picture.

## Separate instruments

The six stems use about 140 MB of memory per minute, so a song opens with the original
recording. The first touch of the mixer calls `engine.replace()`: the stems load in the
background, start at the same moment on a new stretch node, and a 40 ms crossfade hides the
change. All twelve channels go through that one node. `music/mixer.ts` turns mute, solo and volume
into one gain per stem.

## From sound to tab

```
recording ─ separator ─► guitar stem ─┬─ Guitab ────► probabilities per string and fret
                                      ├─ MuScriptor ► notes without strings
                                      └─ Klangio ───► scores for down and up strokes
beats ────────────────────────────────┬─ tab/: combine → place on beats → choose positions
                                      └► TabAnalysis (JSON) → alphaTex → alphaTab draws it
```

All three read the guitar stem, so their cache keys contain the key of the separation. Asking for
a tab or for strokes queues whatever is missing, in order. `tab.py` takes milliseconds, so a better
rule improves every existing tab without running a model again.

The tuning and the capo are columns of the song. They only decide where a note is played, so changing
them recomputes the tab and never runs a model. `strums.py` finds strokes in Klangio's scores and
keeps those in bars where the notes of the tab form full chords.

Corrections by hand (`corrections.py`) come last, on a copy. A song from GuitarSet also has an original
tab (`originals.py`, `fingerprint.py`). It takes none of these steps and is never mixed with this one.

alphaTab reports where it drew each column. `TabView` moves its own cursor there from the audio
clock, like everything else that moves. `audio/overlay.ts` can play the written notes on that clock.

## The optional AI review

```
draft ─ review/edits.py: 15 s passages ─► question ─► reviewer.py ─► OpenAI (text and pictures)
guitar stem ─ picture.py: spectrogram ──►    │             ▲ token from chatgpt.py (Keychain)
video ─ still frames ───────────────────►    │             │
reviewed tab ◄─ edits on a copy ◄─ checks ◄──┴── answer ◄──┘   twice for each passage
```

`manager.py` runs it, one request at a time, and stores each finished passage in SQLite
(`archive.py`). `tab.py` first arranges notes and then writes bars; the edits are applied to a copy in
between. The event stream carries named events for the review and the account.

## The iPhone

```
iPhone app (ios/) ── Wi-Fi, token ──► phone.py, port 8322: only GET, only a list of routes ─► library, store
browser ───────────── this Mac ─────► main.py, port 8321: everything
```

Both listeners share one process and the same services, but they are two applications: what is not written in
`READABLE` does not exist for a phone. The phone downloads the FLAC and the answers as they are, and keeps them.

In the app, `Library` knows the Mac and the saved songs, `SongSession` is one open song, and `Player` plays it. All
files go through one mixer and one time-pitch unit. `PlaybackPlan` says which samples follow each other; the
players are scheduled from it, and the position on screen is read back through it.

## Raw versus interpreted

| Stored, never changed | Computed on request |
|---|---|
| beat and downbeat times, frame logits | steady beats, measures, meter, tempo map |
| six stems, as the model returned them | "rest": the recording minus the five named stems |
| string and fret probabilities; MuScriptor's notes | the tab: which notes, rhythm, positions, tuning |
| scores for down and up strokes, every 10 ms | strokes, and the passages that are strummed |
| 170 chord scores per 93 ms frame | chords at each level (Simple, Beginner) |

The chord *grid* also places each chord on its nearest beat, as written charts do. The
timeline and the active chord keep the detected times.

## Extending

- **New model:** one adapter and one `ModelSpec`. See "Adding a model" in `CLAUDE.md`.
- **New audio engine:** implement `AudioEngine`, change one line in `store/engine.ts`.

## Study in this order

1. `frontend/src/audio/clock.ts`: small, and the heart of synchronization
2. `backend/src/rosace/models/base.py`: the adapter contract
3. `backend/src/rosace/models/chordmini/__init__.py`: a full inference pipeline
4. `backend/src/rosace/music/chords.py`: post-processing as a pure function
5. `backend/src/rosace/analysis/store.py`: content-addressed caching
6. `backend/src/rosace/analysis/jobs.py` and `worker.py`: process isolation
