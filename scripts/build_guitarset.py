"""Make backend/src/guitar_ai/guitarset/clips.npz from the GuitarSet data set.

Needs annotation.zip, audio_mono-mic.zip and audio_mono-pickup_mix.zip from
https://zenodo.org/records/3371780, each unpacked in its own folder:

    cd backend && uv run python ../scripts/build_guitarset.py ANNOTATION MIC PICKUP
"""

import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import soundfile as sf

from guitar_ai.analysis.fingerprint import fingerprint
from guitar_ai.analysis.originals import CLIPS
from guitar_ai.models.guitab.vendor.notes import OPEN_PITCH

# Known mistakes, https://github.com/marl/GuitarSet/issues/5: these notes are written too late.
LATE = {"04_BN3-154-E_comp": 0.409, "04_Jazz1-200-B_comp": 0.309}


def read(paths: tuple[Path, Path, Path]) -> dict:
    labels, *recordings = paths
    clip = json.loads(labels.read_text())
    by_kind: dict[str, list] = {}
    for part in clip["annotations"]:
        by_kind.setdefault(part["namespace"], []).append(part["data"])
    notes = set()
    for index, played in enumerate(by_kind["note_midi"]):  # from the low E up
        string = 6 - index
        for note in played:
            start = max(note["time"] - LATE.get(labels.stem, 0.0), 0.0)
            fret = round(note["value"]) - OPEN_PITCH[string]
            assert 0 <= fret <= 24, (labels.stem, note)
            notes.add((round(start, 4), round(start + note["duration"], 4), string, fret))
    beats, (tempo,) = by_kind["beat_position"][0], by_kind["tempo"][0]
    times = np.array([beat["time"] for beat in beats])
    assert np.allclose(times, np.arange(len(times)) * 60 / tempo["value"], atol=1e-3)
    assert [beat["value"]["position"] for beat in beats[:5]] == [1, 2, 3, 4, 1]
    return {
        "name": labels.stem,
        "seconds": clip["file_metadata"]["duration"],
        "bpm": tempo["value"],
        "beats": len(times),
        "notes": sorted(notes),
        # The chords that the players were given to play over.
        "chords": [(c["time"], c["time"] + c["duration"], c["value"]) for c in by_kind["chord"][0]],
        "prints": [fingerprint(*sf.read(path, dtype="float32")) for path in recordings],
    }


def main() -> None:
    annotation, mic, pickup = map(Path, sys.argv[1:])
    files = [
        (labels, mic / f"{labels.stem}_mic.wav", pickup / f"{labels.stem}_mix.wav")
        for labels in sorted(annotation.glob("*.jams"))
    ]
    with Pool(5) as pool:
        clips = pool.map(read, files)
    prints = [p for clip in clips for p in clip["prints"]]
    notes = [note for clip in clips for note in clip["notes"]]
    chords = [chord for clip in clips for chord in clip["chords"]]
    np.savez_compressed(
        CLIPS,
        names=np.array([c["name"] for c in clips]),
        seconds=np.array([c["seconds"] for c in clips]),
        bpm=np.array([c["bpm"] for c in clips]),
        beats=np.array([c["beats"] for c in clips]),
        # Everything of all clips in a row, and where each clip ends.
        note_ends=np.cumsum([len(c["notes"]) for c in clips]),
        note_times=np.array([n[:2] for n in notes], dtype=np.float32),
        note_places=np.array([n[2:] for n in notes], dtype=np.uint8),
        chord_ends=np.cumsum([len(c["chords"]) for c in clips]),
        chord_times=np.array([c[:2] for c in chords]),
        chord_labels=np.array([c[2] for c in chords]),
        print_ends=np.cumsum([len(p) for p in prints]),  # microphone, pickup, microphone, ...
        prints=np.concatenate(prints),
    )
    print(f"{len(clips)} clips, {len(notes)} notes, {CLIPS.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
