"""BS-RoFormer, reduced to what inference needs.

From https://github.com/ZFTurbo/Music-Source-Separation-Training (MIT), commit
749d161cc8ab3095a9ee2d3c289f2e44a474c57c, models/bs_roformer. Removed: training losses, linear
attention, PoPE, CUDA settings and checkpointing. Names are unchanged, so checkpoints still load.
"""

import torch
import torch.nn.functional as F
from einops import pack, rearrange, unpack
from rotary_embedding_torch import RotaryEmbedding
from torch import nn


class RMSNorm(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.scale = dim**0.5
        self.gamma = nn.Parameter(torch.ones(dim))

    def forward(self, x):
        return F.normalize(x, dim=-1) * self.scale * self.gamma


class FeedForward(nn.Module):
    def __init__(self, dim, mult=4):
        super().__init__()
        inner = int(dim * mult)
        self.net = nn.Sequential(
            RMSNorm(dim),
            nn.Linear(dim, inner),
            nn.GELU(),
            nn.Identity(),  # dropout while training
            nn.Linear(inner, dim),
            nn.Identity(),
        )

    def forward(self, x):
        return self.net(x)


class Attention(nn.Module):
    def __init__(self, dim, heads, dim_head, rotary_embed):
        super().__init__()
        self.heads = heads
        inner = heads * dim_head
        self.rotary_embed = rotary_embed
        self.norm = RMSNorm(dim)
        self.to_qkv = nn.Linear(dim, inner * 3, bias=False)
        self.to_gates = nn.Linear(dim, heads)
        self.to_out = nn.Sequential(nn.Linear(inner, dim, bias=False), nn.Identity())

    def forward(self, x):
        x = self.norm(x)
        q, k, v = rearrange(self.to_qkv(x), "b n (qkv h d) -> qkv b h n d", qkv=3, h=self.heads)
        q = self.rotary_embed.rotate_queries_or_keys(q)
        k = self.rotary_embed.rotate_queries_or_keys(k)
        out = F.scaled_dot_product_attention(q, k, v)
        out = out * rearrange(self.to_gates(x), "b n h -> b h n 1").sigmoid()
        return self.to_out(rearrange(out, "b h n d -> b n (h d)"))


class Transformer(nn.Module):
    def __init__(self, dim, heads, dim_head, rotary_embed):
        super().__init__()
        self.layers = nn.ModuleList(
            [nn.ModuleList([Attention(dim, heads, dim_head, rotary_embed), FeedForward(dim)])]
        )

    def forward(self, x):
        for attn, ff in self.layers:
            x = attn(x) + x
            x = ff(x) + x
        return x


class BandSplit(nn.Module):
    def __init__(self, dim, dim_inputs):
        super().__init__()
        self.dim_inputs = dim_inputs
        self.to_features = nn.ModuleList(
            nn.Sequential(RMSNorm(size), nn.Linear(size, dim)) for size in dim_inputs
        )

    def forward(self, x):
        bands = x.split(self.dim_inputs, dim=-1)
        return torch.stack(
            [f(band) for band, f in zip(bands, self.to_features, strict=True)], dim=-2
        )


class MaskEstimator(nn.Module):
    def __init__(self, dim, dim_inputs, expansion=4):
        super().__init__()
        hidden = dim * expansion
        self.to_freqs = nn.ModuleList(
            nn.Sequential(
                nn.Sequential(nn.Linear(dim, hidden), nn.Tanh(), nn.Linear(hidden, size * 2)),
                nn.GLU(dim=-1),
            )
            for size in dim_inputs
        )

    def forward(self, x):
        bands = x.unbind(dim=-2)
        return torch.cat([f(band) for band, f in zip(bands, self.to_freqs, strict=True)], dim=-1)


FREQS_PER_BANDS = (2,) * 24 + (4,) * 12 + (12,) * 8 + (24,) * 8 + (48,) * 8 + (128, 129)


class BSRoformer(nn.Module):
    """Stereo in, one stereo signal per stem out. Sizes are those of the SW checkpoint."""

    def __init__(self, dim=256, depth=12, num_stems=6, heads=8, dim_head=64):
        super().__init__()
        time_rotary, freq_rotary = RotaryEmbedding(dim=dim_head), RotaryEmbedding(dim=dim_head)
        self.layers = nn.ModuleList(
            nn.ModuleList(
                [
                    Transformer(dim, heads, dim_head, time_rotary),
                    Transformer(dim, heads, dim_head, freq_rotary),
                ]
            )
            for _ in range(depth)
        )
        self.final_norm = RMSNorm(dim)
        sizes = tuple(2 * f * 2 for f in FREQS_PER_BANDS)  # complex numbers, two channels
        self.band_split = BandSplit(dim, sizes)
        self.mask_estimators = nn.ModuleList(MaskEstimator(dim, sizes) for _ in range(num_stems))
        self.stft_kwargs = dict(n_fft=2048, hop_length=512, win_length=2048, normalized=False)

    def forward(self, raw_audio):
        length = raw_audio.shape[-1]
        window = torch.hann_window(2048, device=raw_audio.device)
        raw_audio, shape = pack([raw_audio], "* t")
        stft = torch.stft(raw_audio, **self.stft_kwargs, window=window, return_complex=True)
        (stft,) = unpack(torch.view_as_real(stft), shape, "* f t c")
        stft = rearrange(stft, "b s f t c -> b (f s) t c")  # frequencies hold both channels

        x = self.band_split(rearrange(stft, "b f t c -> b t (f c)"))
        for time_transformer, freq_transformer in self.layers:
            x = rearrange(x, "b t f d -> b f t d")
            x, shape = pack([x], "* t d")
            (x,) = unpack(time_transformer(x), shape, "* t d")
            x = rearrange(x, "b f t d -> b t f d")
            x, shape = pack([x], "* f d")
            (x,) = unpack(freq_transformer(x), shape, "* f d")
        x = self.final_norm(x)

        mask = torch.stack([estimate(x) for estimate in self.mask_estimators], dim=1).float()
        mask = torch.view_as_complex(rearrange(mask, "b n t (f c) -> b n f t c", c=2).contiguous())
        stems = torch.view_as_complex(rearrange(stft, "b f t c -> b 1 f t c").contiguous()) * mask
        count = stems.shape[1]
        stems = rearrange(stems, "b n (f s) t -> (b n s) f t", s=2)
        stems[:, 0] = 0.0  # no constant offset
        audio = torch.istft(stems, **self.stft_kwargs, window=window, length=length)
        return rearrange(audio, "(b n s) t -> b n s t", s=2, n=count)
