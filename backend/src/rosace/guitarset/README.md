# GuitarSet

`clips.npz` holds the notes, chords, tempo and audio fingerprints of the 360 recordings of GuitarSet 1.1.0,
made by `scripts/build_guitarset.py`. It contains no audio.

Q. Xi, R. Bittner, J. Pauwels, X. Ye and J. P. Bello, "GuitarSet: A Dataset for Guitar Transcription",
ISMIR 2018. <https://zenodo.org/records/3371780>, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Changed: pitches are rounded to frets, and the notes of two clips
(`04_BN3-154-E_comp`, `04_Jazz1-200-B_comp`) are moved earlier, because they were annotated too late
([issue 5](https://github.com/marl/GuitarSet/issues/5)).
