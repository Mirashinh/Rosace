# Rosace

Add a song and see its chords. Rosace shows which chord to play now and which one comes next, in time with
the music. Slow a song down, loop the hard part, take the guitar out and play it yourself.

Everything runs on your Mac. Recordings are never uploaded: they only go to an [iPhone](#on-your-iphone) that you
connect yourself, over your own Wi-Fi. The internet is used only to download models once,
when you paste a YouTube link, and for the optional [AI review](#ai-review-of-a-tab).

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

- **Add a song**: a file (MP3, WAV, FLAC, M4A, MP4), dropped on the window or chosen, or a YouTube link. The
  chords appear by themselves. Only add songs you have the right to use: downloading is generally against
  YouTube's terms, and copyright still applies.
- **Simple** shows the chords as people play them, **Beginner** only major and minor ones. With a **capo**, the
  diagrams show the shapes to play.
- Drag across bars or the waveform to loop them. Click to go somewhere. A video plays in time with the sound.
- The button at the top right opens **sound and guitar**: hear everyone, only the guitar, or everyone but the
  guitar; metronome; tuning. All guitars stay together: lead and rhythm are not separated.
- **Tab** writes the guitar part note by note, when you ask for it. It is a first draft: some notes will be
  missing or wrong, and pale ones are less certain. An arrow marks a chord that is strummed. It can be saved
  for Guitar Pro.
- **Edit** corrects a tab. Click a place, then the fret on the neck, and hear it. Drag a note to move it, copy a
  bar over another, undo everything. Your changes stay when you change the tuning or make a new tab.
- **Advanced**, folded away in the same panel, shows which models listened and offers others, other readings of
  the beats, strumming, and the AI review.
- Recordings from [GuitarSet](https://zenodo.org/records/3371780) (CC BY 4.0) show their original tab.

Chord recognition makes mistakes, mostly on sevenths, suspensions and inversions.

## On your iPhone

An app for iPhone shows the chords and plays the songs, also without the Mac once a song was opened.
[How to install and connect it](ios/README.md). In short: turn it on in Settings, under iPhone, and scan the code.

- It is off until you turn it on, and off again when Rosace restarts.
- A connected iPhone can read songs, chords and sound, and change nothing. You can remove it in Settings.
- What is sent is **not encrypted**. Use it on a network you trust, such as at home.

## Give it to a friend

```bash
./scripts/package.sh
```

This makes `build/Rosace.zip` (3 MB). It contains the app and nothing of yours. Your friend needs a Mac with an
Apple chip and Homebrew, and starts it with a double-click. For private use: several models may not be used
commercially, and some are not included at all (see [models](docs/model_registry.md)).

## Where things are

| Path | Contents |
|---|---|
| `data/library` | Imported recordings: original, decoded audio, waveform and silent video |
| `data/analysis` | Raw model predictions |
| `data/rosace.db` | Library and analysis metadata |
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
the macOS Keychain. `ROSACE_OFFLINE=1` switches all of this off.

## If YouTube links stop working

YouTube changes often. Update the downloader, then restart Rosace:

```bash
uv lock --project backend --upgrade-package yt-dlp
```

## Licences

Beat This! and ChordMini come from MIT-licensed repositories, Klangio's strumming model from an
Apache 2.0 one. The code of Demucs is MIT, but its author believes the weights are for
non-commercial use only. Guitab and MuScriptor have non-commercial weights, and the licence of BS-RoFormer SW is unknown; see the [registry](docs/model_registry.md).
