"""Features and windowed prediction of Guitab.

From https://github.com/DanieleMorotti/guitab (MIT), commit
b2537dcd1ad68fa2c1cde35496a353b0a33081d6, guitab/audio.py and inference.py.
Removed: file handling, downloads and the language model.
"""

import numpy as np
import torch

from .notes import HOP, SR

N_BINS = 288
BINS_PER_OCTAVE = 36
FMIN_NOTE = "E1"


def compute_cqt(y):
    import librosa

    c = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz(FMIN_NOTE), n_bins=N_BINS,
                           bins_per_octave=BINS_PER_OCTAVE))
    db = librosa.amplitude_to_db(c, ref=np.max(c) + 1e-9, top_db=80.0)
    return ((db + 80.0) / 80.0).T.astype(np.float16)  # [T, F] in [0, 1]


@torch.no_grad()
def predict(model, feat, device, win=432, hop=288, batch=16):
    """feat [T, 288] -> (tab_probs [T, 6, 21], onset_probs [T, 6]) with overlapping windows, `batch` windows per forward
    pass (all windows have the same length)."""
    t_total = len(feat)
    tab = np.zeros((t_total, 6, model.n_classes), dtype=np.float32)
    onset = np.zeros((t_total, 6), dtype=np.float32)
    weight = np.zeros((t_total, 1), dtype=np.float32)
    starts = list(range(0, max(t_total - win, 0) + 1, hop))
    if starts[-1] + win < t_total:
        starts.append(t_total - win)
    taper = np.hanning(win + 2)[1:-1].astype(np.float32)[:, None] + 1e-3
    for b in range(0, len(starts), batch):
        group = starts[b:b + batch]
        x = torch.from_numpy(np.stack([np.asarray(feat[s:s + win], dtype=np.float32) for s in group])).to(device)
        out = model(x)
        tab_b = torch.softmax(out["tab"].float(), -1).cpu().numpy()
        onset_b = torch.sigmoid(out["onset"].float()).cpu().numpy()
        n = x.shape[1]
        w = taper[:n]
        for i, s in enumerate(group):
            tab[s:s + n] += tab_b[i] * w[:, :, None]
            onset[s:s + n] += onset_b[i] * w
            weight[s:s + n] += w
    return tab / weight[:, :, None], onset / weight
