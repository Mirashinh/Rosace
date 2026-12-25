# Model registry

Checked on 2026-12-24. "Verified" means that it ran here, not that it is accurate.

## Installed

| | Beat This! small0 | ChordMini BTC-CL |
|---|---|---|
| Purpose | Beats and downbeats | Chords, 170 classes |
| Repository | [CPJKU/beat_this](https://github.com/CPJKU/beat_this) 1.1.0 | [ptnghia-j/ChordMini](https://github.com/ptnghia-j/ChordMini) `aa6e3a8` |
| Weights | 8.1 MB, JKU cloud | 36 MB, in the repository |
| Code licence | MIT | MIT |
| Weights licence | MIT | Repository is MIT; checkpoints not named explicitly |
| Device used | CPU (MPS works) | CPU (MPS works) |
| Verified | Clicks found within 50 ms | Matches upstream on 853/853 frames |
| Limitations | May report half or double tempo. Downbeats need real music: unreliable on bare clicks. | No inversions or extensions beyond sevenths. Frames of 93 ms. |

### Demucs `htdemucs_6s`

| | |
|---|---|
| Purpose | Six stems: vocals, guitar, bass, drums, piano, other |
| Repository | [adefossez/demucs](https://github.com/adefossez/demucs) 4.1.0, the maintained home |
| Weights | 55 MB safetensors, [adefossez/HTDemucs-6s](https://huggingface.co/adefossez/HTDemucs-6s) `3c5ee47` |
| Code licence | MIT |
| Weights licence | **Not stated.** The author writes that CC BY-NC (non-commercial) likely applies |
| Device used | MPS |
| Verified | Stems aligned to the sample with the recording; MPS equals CPU within 100 dB |
| Limitations | Experimental according to its authors. Piano leaks and has artefacts. All guitars together. Separation quality has not been judged by ear here. |

### For tabs

| | BS-RoFormer SW | Guitab E25 | MuScriptor Medium |
|---|---|---|---|
| Purpose | Six stems, cleaner guitar than Demucs | Strings and frets | Second opinion on the notes |
| Code | [MSST](https://github.com/ZFTurbo/Music-Source-Separation-Training) `749d161`, MIT | [guitab](https://github.com/DanieleMorotti/guitab) `b2537dc`, MIT | [muscriptor](https://github.com/muscriptor/muscriptor) 0.4.0, MIT |
| Weights | 699 MB | 25 MB | 1.2 GB, downloaded by hand after accepting the licence |
| Weights licence | **Unknown** | **CC BY-NC-SA 4.0** | **CC BY-NC 4.0** |
| Device | MPS, half precision | MPS | MPS, half precision |
| Verified | Reduced network equals the original exactly | GPU and CPU give the same notes | Timing on test signals; pitches only on real music |
| Limitations | Slow. Optional. | Solo guitar in standard tuning; weak with other instruments | No strings or frets. Unreliable on the full mix here. |

**Optional, chosen per song:** Beat This! `final0`, "large" (81 MB, same source and licence, SHA-256
`8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331`, holds only tensors). Better on
one real song and slightly worse on another: see [benchmarks.md](benchmarks.md).

## Planned

| Model | Milestone | Weights | Licence | Notes |
|---|---|---|---|---|
| [Klangio strumming](https://github.com/Klangio/guitar-strumming-transcription) | 5 | 134 MB, Git LFS | Apache 2.0 | Acoustic strumming. Checkpoint not yet inspected for safety. |

**Non-commercial weights:** Guitab, MuScriptor, probably Demucs, and BS-RoFormer SW with its unknown licence cannot be used if GuitarAI is ever sold.

## Future candidates, not verified

Basic Pitch, Noise2Fret, TabCNN GuitarProFX, TART, Harkn Orchestra, Open-Fret-Tab,
GuitarTab, Music-Source-Separation-Training, CREPE. Links are in `PROJECT_SPEC.md`, 6.7.

## Tried, not part of the app

| | GAPS, checkpoint `12200_iterations` |
|---|---|
| Purpose | Notes of a guitar, without strings |
| Code | [xavriley/piano_transcription_inference](https://github.com/xavriley/piano_transcription_inference) `7568dc7`; MIT according to `setup.py`, no licence file |
| Weights | 99 MB, [xavriley/midi-transcription-models](https://huggingface.co/xavriley/midi-transcription-models) `b7bec65`, SHA-256 `94a7c936ec9fde83686d29007dc256274384e832739cadece39e92cee3b69a7e` |
| Weights licence | MIT. The [GAPS training data](https://zenodo.org/records/13962272) is **CC BY-NC-SA 4.0**, and the authors rely on fair use for its recordings |
| Verified | The file holds tensors and plain NumPy arrays only, and loads with `weights_only=True`. Same notes as the author's code, on CPU and MPS |
| Result | Not clearly better: see [benchmarks.md](benchmarks.md) |

Basic Pitch 0.4.0 (Spotify, Apache 2.0) served as an independent referee.
