"""Note extraction of Guitab. Kept apart from the network, so it can run without PyTorch.

From https://github.com/DanieleMorotti/guitab (MIT), commit
b2537dcd1ad68fa2c1cde35496a353b0a33081d6, guitab/guitar.py and inference.py. The rules are described there.
"""

OPEN_PITCH = {6: 40, 5: 45, 4: 50, 3: 55, 2: 59, 1: 64}  # string number (1 = high E) -> MIDI pitch
STRINGS = [6, 5, 4, 3, 2, 1]  # label column order of the model heads: low E .. high E

SR = 22050
HOP = 256
FPS = SR / HOP

# tuned on GuitarSet validation (player 04) with scripts/evaluate.py --tune
DEFAULT_PARAMS = {"onset": 0.6, "frame": 0.6, "min_frames": 3, "legato": 8, "orphan": False, "fret_frames": 3, "dedup": 4,
                  "reattack": 0.75}


def extract_notes(tab, onset, params=None):
    p = {**DEFAULT_PARAMS, **(params or {})}
    t_total = len(tab)
    notes = []
    for col in range(6):
        string = STRINGS[col]
        active = 1.0 - tab[:, col, 0]
        frets = tab[:, col, 1:].argmax(-1)
        o = onset[:, col]
        peaks = [t for t in range(t_total) if o[t] >= p["onset"] and o[t] >= o[max(t - 1, 0)] and o[t] > o[min(t + 1, t_total - 1)]]
        peak_set = set(peaks)
        t = 0
        while t < t_total:
            start = None
            if t in peak_set:
                start = t
            elif p["orphan"] and active[t] > p["frame"] and (t == 0 or active[t - 1] <= p["frame"]):
                run = active[t:t + p["min_frames"]]
                if len(run) == p["min_frames"] and (run > p["frame"]).all():
                    start = t
            if start is None:
                t += 1
                continue
            head = tab[start:start + p["fret_frames"], col, 1:].mean(0)
            fret = int(head.argmax())
            end, changed = start + 1, 0
            while end < t_total:
                if end in peak_set or active[end] <= p["frame"]:
                    break
                changed = changed + 1 if frets[end] != fret else 0
                if changed >= p["legato"]:
                    end -= changed - 1
                    break
                end += 1
            if end - start >= 2 or start in peak_set:
                score = float(max(o[start], active[start]))
                notes.append({"onset": start / FPS, "offset": end / FPS, "string": string, "fret": fret,
                              "pitch": OPEN_PITCH[string] + fret, "score": score,
                              "fret_conf": float(tab[start:max(end, start + 1), col, fret + 1].mean())})
            # legato change: the next note starts where the fret changed (no onset needed)
            if end < t_total and end not in peak_set and active[end] > p["frame"]:
                peak_set.add(end)
            t = max(end, start + 1)
    notes = sorted(notes, key=lambda n: (n["onset"], n["string"]))
    if p["dedup"]:
        notes = drop_duplicates(notes, p["dedup"] / FPS)
    for n in notes:
        del n["fret_conf"]
    if p["reattack"]:
        notes = merge_reattacks(notes, onset, p["reattack"])
    return notes


def merge_reattacks(notes, onset, thr):
    """Merge a note into the previous note on the same string and fret when it starts where that note ends and its
    onset probability is below thr (the onset head split one ringing note in two)."""
    out, last = [], {}
    for n in sorted(notes, key=lambda n: n["onset"]):
        prev = last.get(n["string"])
        t, col = int(round(n["onset"] * FPS)), STRINGS.index(n["string"])
        if prev is not None and prev["fret"] == n["fret"] and abs(prev["offset"] - n["onset"]) <= 1.5 / FPS and onset[t, col] < thr:
            prev["offset"] = n["offset"]
            continue
        out.append(n)
        last[n["string"]] = n
    return sorted(out, key=lambda n: (n["onset"], n["string"]))


def drop_duplicates(notes, window):
    """Same pitch starting on two strings within `window` s: keep the note with the higher fret posterior."""
    keep = [True] * len(notes)
    for i, a in enumerate(notes):
        for j in range(i + 1, len(notes)):
            b = notes[j]
            if b["onset"] - a["onset"] > window:
                break
            if keep[i] and keep[j] and a["pitch"] == b["pitch"] and a["string"] != b["string"]:
                if a["fret_conf"] >= b["fret_conf"]:
                    keep[j] = False
                else:
                    keep[i] = False
    return [n for n, k in zip(notes, keep) if k]
