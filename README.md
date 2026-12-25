# GuitarAI

Practice guitar with your own recordings. Import a song, slow it down without changing its
pitch, loop the hard parts, and follow beats, bars and chords detected by AI on your Mac.

Everything runs locally. Recordings are never uploaded. The internet is used only to download
models once, when you paste a YouTube link, and for the optional [AI review](#ai-review-of-a-tab).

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
- **Tuning** and **capo** can be set for each song in the panel on the right, and the tab, the
  chord shapes and the Guitar Pro file follow at once. Automatic only tells standard and Drop D apart.
- **Strumming** finds down and up strokes (135 MB download, about 20 s per song). They appear in the
  chord grid and above the tab, only where the guitar is strummed rather than picked. A dot means that
  the direction is unclear. Check them by ear: the model partly guesses directions from the rhythm.
- **Tabs** shows strings and frets, **Both** shows them under the chord grid. Press **Make a better
  tab** (about half the song's length) or **Make a quick tab**. Click a note to go there, drag across
  bars to loop, and save the result for Guitar Pro. A tab is a first draft to correct by ear. Paler
  notes are less certain. **T** plays the written tab with the song, or alone if you mute the song
  with **M**, and **Guitab only** shows the tab without the second opinion.
- An arrow beside a chord means that it is strummed, and points the way the hand crosses the strings: up on the
  page is from the low strings to the high ones. Only strums slow enough to measure have one.
- **Correct notes** with the pencil above the tab, or **E**. Click a note or a free place on a string and
  type its fret. Arrows move the selection; with ⌥ they move the note. ⌫ removes, ⌘Z undoes. Corrected
  notes are blue. They are saved as you go, and stay when you change the tuning or make a new tab.
- If a recording comes from [GuitarSet](https://zenodo.org/records/3371780) (CC BY 4.0), the app recognises it
  and shows its **Original** tab, apart from the **Generated** one. GuitarSet has 360 short improvised clips
  and no known songs.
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

## A second opinion for tabs

MuScriptor checks the notes and finds missing ones. Its makers ask you to accept a non-commercial
licence: do that on [its page](https://huggingface.co/MuScriptor/muscriptor-medium), download
`model.safetensors` (1.2 GB) there, and save it as `weights/muscriptor-medium.safetensors`. Without
it, tabs come from Guitab alone.

## AI review of a tab

Optional, and off until you use it. An OpenAI model checks the draft and proposes corrections, paid for
by the limits of your own ChatGPT plan. It **cannot hear** the recording: OpenAI does not accept audio
this way, so it gets a picture of the sound. Whether tabs get better has not been measured.

1. Make a tab. Then press **Review** under "AI review" in the panel on the right.
2. Press **Continue with ChatGPT**. Your browser opens OpenAI's page: sign in and allow it.
3. Choose the bars at the playhead or the whole song, and press **Send and review**.

- **Sent to OpenAI:** the draft notes with their times, bars, chords, tuning and capo; a picture of the
  isolated guitar's sound; and still frames if the song has a video, unless you switch them off.
- **Not sent:** audio, title, artist, files.
- **Requests:** at most two for every 15 seconds. A song of 3:24 needs up to 28.

Changed notes are green. **Combined** shows your draft again: it is never overwritten. A review that
stops keeps what is finished, and **Go on** does the rest. Sign out in Settings; the sign-in is kept in
the macOS Keychain. `GUITAR_AI_OFFLINE=1` switches all of this off.

## If YouTube links stop working

YouTube changes often. Update the downloader, then restart GuitarAI:

```bash
uv lock --project backend --upgrade-package yt-dlp
```

## Licences

Beat This! and ChordMini come from MIT-licensed repositories, Klangio's strumming model from an
Apache 2.0 one. The code of Demucs is MIT, but its author believes the weights are for
non-commercial use only. Guitab and MuScriptor have non-commercial weights, and the licence of BS-RoFormer SW is unknown; see the [registry](docs/model_registry.md).
