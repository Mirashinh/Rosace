"""The network. See __init__.py for its origin, licence and what was changed."""

import torch
import torch.nn as nn
import torch.nn.functional as F

SAMPLE_RATE = 16000
FRAMES_PER_SECOND = 100
WINDOW = 2048
MEL_BINS = 229
EPS = 0.01  # upstream passes its momentum in the place of eps, so it was trained like this


class ConvBlock(nn.Module):
    def __init__(self, in_channels, out_channels):
        super().__init__()
        self.conv1 = nn.Conv2d(in_channels, out_channels, (3, 3), padding=(1, 1), bias=False)
        self.conv2 = nn.Conv2d(out_channels, out_channels, (3, 3), padding=(1, 1), bias=False)
        self.bn1 = nn.BatchNorm2d(out_channels, EPS)
        self.bn2 = nn.BatchNorm2d(out_channels, EPS)

    def forward(self, x):
        x = F.relu(self.bn1(self.conv1(x)))
        x = F.relu(self.bn2(self.conv2(x)))
        return F.avg_pool2d(x, kernel_size=(1, 2))


class AcousticModelCRnn8Dropout(nn.Module):
    def __init__(self, classes_num):
        super().__init__()
        self.conv_block1 = ConvBlock(1, 48)
        self.conv_block2 = ConvBlock(48, 64)
        self.conv_block3 = ConvBlock(64, 96)
        self.conv_block4 = ConvBlock(96, 128)
        self.fc5 = nn.Linear(1792, 768, bias=False)
        self.bn5 = nn.BatchNorm1d(768)
        self.gru = nn.GRU(768, 256, num_layers=2, batch_first=True, bidirectional=True)
        self.fc = nn.Linear(512, classes_num)

    def forward(self, x):
        """(batch, 1, time, mel bins) -> (batch, time, classes)"""
        for block in (self.conv_block1, self.conv_block2, self.conv_block3, self.conv_block4):
            x = block(x)
        x = x.transpose(1, 2).flatten(2)
        x = F.relu(self.bn5(self.fc5(x).transpose(1, 2)).transpose(1, 2))
        (x, _) = self.gru(x)
        return torch.sigmoid(self.fc(x))


class Stft(nn.Module):
    """torchlibrosa computes the spectrum as a convolution, with its weights in the checkpoint."""

    def __init__(self):
        super().__init__()
        bins = WINDOW // 2 + 1
        hop = SAMPLE_RATE // FRAMES_PER_SECOND
        self.conv_real = nn.Conv1d(1, bins, WINDOW, stride=hop, bias=False)
        self.conv_imag = nn.Conv1d(1, bins, WINDOW, stride=hop, bias=False)

    def forward(self, x):
        x = F.pad(x[:, None, :], (WINDOW // 2, WINDOW // 2), mode="reflect")
        return (self.conv_real(x) ** 2 + self.conv_imag(x) ** 2).transpose(
            1, 2
        )  # (batch, time, bins)


class Spectrogram(nn.Module):
    def __init__(self):
        super().__init__()
        self.stft = Stft()


class LogmelFilterBank(nn.Module):
    def __init__(self):
        super().__init__()
        self.melW = nn.Parameter(torch.empty(WINDOW // 2 + 1, MEL_BINS))


class RegressionWithChordsCRNN(nn.Module):
    def __init__(self, classes_num_strums: int = 3, classes_num_chords: int = 24):
        super().__init__()
        self.spectrogram_extractor = Spectrogram()
        self.logmel_extractor = LogmelFilterBank()
        self.bn0 = nn.BatchNorm2d(MEL_BINS, EPS)
        self.reg_strums_model = AcousticModelCRnn8Dropout(classes_num_strums)
        self.chords_model = AcousticModelCRnn8Dropout(classes_num_chords)
        self.chords_gru = nn.GRU(
            classes_num_strums + classes_num_chords, 256, batch_first=True, bidirectional=True
        )
        self.chords_fc = nn.Linear(512, classes_num_chords)

    def forward(self, x):
        """(batch, samples) -> strums (batch, time, 3) and chords (batch, time, 24)"""
        x = self.spectrogram_extractor.stft(x)
        x = 10.0 * torch.log10(torch.clamp(x @ self.logmel_extractor.melW, min=1e-10))
        x = self.bn0(x[:, None].transpose(1, 3)).transpose(1, 3)
        strums = self.reg_strums_model(x)
        (y, _) = self.chords_gru(torch.cat((self.chords_model(x), strums), dim=2))
        return strums, torch.sigmoid(self.chords_fc(y))
