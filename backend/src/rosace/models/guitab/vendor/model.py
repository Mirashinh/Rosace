"""The Guitab tab model, reduced to the published E25 size.

From https://github.com/DanieleMorotti/guitab (MIT), commit
b2537dcd1ad68fa2c1cde35496a353b0a33081d6, guitab/model.py. Removed: other sizes and training helpers.
"""

import math

import torch
import torch.nn as nn
import torch.nn.functional as F

BASE_BIN = 36  # E2 in a CQT starting at E1 with 36 bins/oct
N_PITCH_BINS = 144
HARMONICS = [0.5, 1, 2, 3, 4, 5]
SIZES = {"small": {"chans": (64, 128, 256), "d_model": 256, "layers": 4, "heads": 4}}


def conv_block(cin, cout):
    return nn.Sequential(nn.Conv2d(cin, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.GELU())


class TabModel(nn.Module):
    def __init__(self, size="small", n_classes=21, dropout=0.1, max_len=4096):
        super().__init__()
        cfg = SIZES[size]
        c1, c2, c3 = cfg["chans"]
        d = cfg["d_model"]
        self.size = size
        self.shifts = [int(round(36 * math.log2(h))) for h in HARMONICS]
        self.cnn = nn.Sequential(
            conv_block(len(HARMONICS), c1), conv_block(c1, c1), nn.MaxPool2d((1, 3)),  # 144 -> 48 (semitones)
            conv_block(c1, c2), conv_block(c2, c2), nn.MaxPool2d((1, 2)),  # -> 24
            conv_block(c2, c3), conv_block(c3, c3), nn.MaxPool2d((1, 2)),  # -> 12
            nn.Dropout(dropout),
        )
        self.proj = nn.Linear(c3 * 12, d)
        self.pos = nn.Parameter(torch.zeros(1, max_len, d))
        layer = nn.TransformerEncoderLayer(d, cfg["heads"], 4 * d, dropout, activation="gelu", batch_first=True,
                                           norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, cfg["layers"], enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d)
        self.tab_head = nn.Linear(d, 6 * n_classes)
        self.onset_head = nn.Linear(d, 6)
        self.pitch_head = nn.Linear(d, N_PITCH_BINS // 3)
        self.n_classes = n_classes

    def harmonic_stack(self, x):
        # x [B, T, 288] -> [B, 6, T, 144]; bins past the top of the CQT are zero
        pad = F.pad(x, (0, max(self.shifts) + BASE_BIN + N_PITCH_BINS - x.shape[-1]))
        return torch.stack([pad[..., BASE_BIN + s: BASE_BIN + s + N_PITCH_BINS] for s in self.shifts], dim=1)

    def forward(self, x):
        b, t, _ = x.shape
        h = self.cnn(self.harmonic_stack(x))  # [B, C, T, 12]
        h = h.permute(0, 2, 1, 3).reshape(b, t, -1)
        h = self.proj(h)
        h = self.encoder(h + self.pos[:, :t])
        h = self.norm(h)
        return {
            "tab": self.tab_head(h).view(b, t, 6, self.n_classes),
            "onset": self.onset_head(h),
            "pitch": self.pitch_head(h),
        }
