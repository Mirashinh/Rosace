# Roadmap

## Done

### Milestone 0: technical validation
- [x] Machine and tools inspected; uv with a private Python 3.11
- [x] Repositories, weights and licences checked ([registry](docs/model_registry.md))
- [x] Beat This! and ChordMini run on CPU and MPS
- [x] ChordMini port matches the original on 853 of 853 frames
- [x] Stretch engine measured: pitch kept, clock within 1 ms, exact loops

### Milestone 1: practice player
- [x] Import MP3, WAV, FLAC, M4A by button or drag and drop; duplicates detected
- [x] Library that survives restarts; rename and delete
- [x] Waveform, zoom, seek, speed 25-150 % with pitch kept, A/B loop, volume, shortcuts
- [x] `./run.sh`

### Milestone 2: beats and chords
- [x] Background jobs with live progress, cancel and selective re-run
- [x] Beats, bars, meter and tempo without assuming 4/4
- [x] 170-class chords; raw prediction kept, three reversible levels (Standard, Simple, Beginner)
- [x] Chord timeline, chord grid, now/next chord with suggested shapes, bar navigation

### Added after Milestone 2
- [x] Metronome on the detected beats: accented 1, own volume, every other beat
- [x] Steady beats: stray beats removed and bars kept logical, reversible (Steady, As detected)
- [x] Tempo map: an even click per section, with "As played" as an option
- [x] Quarter rests in the chord grid where the whole recording falls silent
- [x] MP4 import, with the picture in time with sound, chords and bars
- [x] YouTube links, downloaded once and then available offline

### Milestone 3: guitar isolation
- [x] MLX and original Demucs compared: the original on MPS is fast enough and exact
- [x] `SourceSeparator` adapter; stems cached and sample-aligned with the canonical file
- [x] Six stereo stems through one stretch node, swapped in without interrupting playback
- [x] Mixer: mute, solo, volume, and presets for guitar only and no guitar
- [x] Rests of the guitar itself, when the recording has a guitar

### Milestone 4: tablature
- [x] BS-RoFormer SW as an optional separator; Demucs stays the default
- [x] Guitab and MuScriptor adapters, each with its own stored result
- [x] Notes of both combined, placed on the detected beats, with playable positions
- [x] Drop D recognised by its low notes
- [x] Three views: Chords, Tabs, Both
- [x] Cursor on the audio clock, click to seek, drag across bars to loop, zoom
- [x] Guitar Pro export
- [x] Hear the written tab, in time with the recording
- [x] Fingering by a model of a hand, after two versions that were judged worse than Guitab

### Milestone 5: advanced transcription
- [x] MuScriptor as an independent transcription, compared and combined with Guitab (in Milestone 4)
- [x] Notes that only one model hears are paler; "Guitab only" shows the first model alone
- [x] Klangio strumming: down and up strokes in the chord grid and above the tab, run on request
- [x] Strokes only where the guitar is strummed; unclear directions shown as a dot
- [x] Tuning and capo chosen per song, in the tab, the chord shapes and the Guitar Pro file

### AI review of a tab, optional
- [x] Sign in with ChatGPT as documented, tokens in the Keychain, everything off by default
- [x] Passages of 15 s, asked twice; strict checks; stored apart from the draft; stop and go on
- [x] A readable picture of the guitar's sound, checked with known notes
- [x] First sign-in and first review with a real account
- [ ] Find out whether it improves tabs, by ear and on a guitar whose notes are known

### 1.0: a product to give to friends
- [x] Chords appear by themselves; tab, sound and models on demand
- [x] New name, new interface in light and dark, tab editor with a neck
- [x] Code sorted by role; a package with a launcher
- [x] iPhone app: chords, player, loop, speed, capo, instruments; songs work without the Mac
- [x] Read-only iPhone access on the home network, off by default, with a QR code
- [x] The iPhone app runs on a real iPhone
- [ ] Try there: lock screen, calls, headphones, Bluetooth, VoiceOver
- [x] Review for showing it to others: licence, notices, privacy, security, automatic checks
- [ ] Somebody who has never seen it uses it, while we watch

## Waiting for a real recording
- [ ] Compare the listening files "Tab test - current" and "Tab test - new" (with GAPS)
- [ ] Judge beats and chords by ear on authorized music (put files in `data/inbox/`)
- [ ] Judge the tabs by ear and with a guitar in hand
- [ ] Judge the strokes on a song that is strummed all the way: the three songs so far are not
- [ ] Judge the chosen tunings on a recording that really uses them
- [ ] Judge the separated guitar, and the rests found in it, by ear
- [x] Compare Beat This! `small0` with `final0`: neither wins on both songs, so it is a per-song choice
- [ ] Compare BTC-CL with 2E1D, if the chords disappoint

## Next: Milestone 6, intelligent correction
- [x] Correct notes by hand: fret, string, time, add, remove, undo; kept through every change of the tab
- [x] Strummed chords as one chord with an arrow, instead of a row of very short notes
- [x] Original tabs for recordings of GuitarSet, apart from the generated tab
- [ ] Alternative fingerings; a personal fingering style
- [x] Fine-tune Guitab on separated guitars: +1.3%, not worth using (docs/benchmarks.md)
- [ ] Consensus between models, only after each one's quality is known

## Later

### Ideas
- [ ] Halve or double the detected tempo; count-in; correct a chord by hand; Tauri packaging
