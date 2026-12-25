"""Inference code from https://github.com/Klangio/guitar-strumming-transcription

Commit 929e403f3256b055c1eea27064ae39f36905359e, Apache License 2.0 (see LICENSE).
Copyright 2024-2025 Klangio GmbH. Author: Sebastian Murgul.

Changed here: training code, dropout and weight initialisation are removed, and torchlibrosa's
spectrogram is replaced by the few lines of it that this model needs. The output is the same.
"""
