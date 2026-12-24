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

## Waiting for a real recording
- [ ] Judge beats and chords by ear on authorized music (put files in `data/inbox/`)
- [ ] Judge the separated guitar, and the rests found in it, by ear
- [x] Compare Beat This! `small0` with `final0`: neither wins on both songs, so it is a per-song choice
- [ ] Compare BTC-CL with 2E1D, if the chords disappoint

## Next: Milestone 4, tablature
- [x] Trial of Guitab on one separated guitar: by ear, too many notes missing
- [ ] Improve the notes first: a cleaner separator, MuScriptor on the full mix, or fine-tuning Guitab
- [ ] Guitab E25 adapter, from the original recording or the guitar stem
- [ ] alphaTab as a renderer following our clock; its synthesizer stays off
- [ ] **Three views: Chords, Tabs, Both. The chord grid stays.**
- [ ] Guitar Pro export

## Later

### Milestone 5: advanced transcription
- [ ] MuScriptor Small, then Medium (needs a Hugging Face login and licence acceptance)
- [ ] Klangio strumming directions
- [ ] Side-by-side comparison with Guitab

### Milestone 6: intelligent correction
- [ ] Playable fingerings (Viterbi), alternatives, manual corrections
- [ ] Consensus between models, only after each one's quality is known

### Ideas
- [ ] Halve or double the detected tempo; count-in; correct a chord by hand; Tauri packaging
