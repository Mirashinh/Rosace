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

**Optional, chosen per song:** Beat This! `final0`, "large" (81 MB, same source and licence, SHA-256
`8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331`, holds only tensors). Better on
one real song and slightly worse on another: see [benchmarks.md](benchmarks.md).

## Planned

| Model | Milestone | Weights | Licence | Notes |
|---|---|---|---|---|
| [mlx-demucs](https://github.com/lextoumbourou/mlx-demucs) `htdemucs_6s` | 3 | 98 MB | MIT stated, no licence file | Not on PyPI despite its README: install from a pinned commit. Small project: compare with the original. |
| [Demucs](https://github.com/adefossez/demucs) 4.1.0 | 3 | - | MIT | Maintained home. `facebookresearch/demucs` is archived. |
| [Guitab E25](https://github.com/DanieleMorotti/guitab) | 4 | 25 MB, safetensors | Code MIT, **weights CC BY-NC-SA 4.0** | Trained on solo steel-string guitar. Author reports about 85 % of notes right on clean recordings and has not tested heavy distortion. No results given for separated stems. |
| [MuScriptor](https://github.com/muscriptor/muscriptor) small, medium | 5 | 412 MB, 1.2 GB | Code MIT, **weights CC BY-NC 4.0** | Requires a Hugging Face login and accepting the licence (automatic approval). |
| [Klangio strumming](https://github.com/Klangio/guitar-strumming-transcription) | 5 | 134 MB, Git LFS | Apache 2.0 | Acoustic strumming. Checkpoint not yet inspected for safety. |

**Non-commercial weights:** Guitab and MuScriptor cannot be used if GuitarAI is ever sold.

## Future candidates, not verified

Basic Pitch, GAPS, Noise2Fret, TabCNN GuitarProFX, TART, Harkn Orchestra, Open-Fret-Tab,
GuitarTab, Music-Source-Separation-Training, CREPE. Links are in `PROJECT_SPEC.md`, 6.7.
