# Measurements

MacBook Pro M5, 24 GB. These are costs and timing checks on **nonmusical test signals**.
No accuracy on real music has been measured yet.

## Analysis, 100 s of audio, through the app

| Model | Device | Load | Process | Peak memory | Speed |
|---|---|---|---|---|---|
| Beat This! small0 | CPU | 1.4 s | 0.7 s | 457 MB | 139x real time |
| ChordMini BTC-CL | CPU | 1.1 s | 2.0 s | 584 MB | 51x real time |

Starting Python adds about a second per run. The very first chord analysis on a machine is
several seconds slower while librosa compiles itself.

## CPU or MPS, 90 s of audio

| Model | CPU | MPS, first call | MPS, warm |
|---|---|---|---|
| Beat This! small0 | 0.6 s | 2.5 s | 0.2 s |
| BTC, one batch of 16 windows | 0.04 s | 0.12 s | 0.01 s |

## Timing

| Check | Result |
|---|---|
| Beats on clicks at 96 and 120 BPM | all found, 15-20 ms late (model grid: 20 ms) |
| Chord changes at 29 known times | median error -8 ms, frames 99.4 % as expected |
| Playback clock against rendered sound, 0.5x to 1x | within 1 ms, also after seeks and loops |
| Pitch of a 440 Hz tone | 440.3 Hz at 1.5x, 440.7 at 0.5x, 441.4 at 0.25x (5 cents) |
| Six stereo stems through one stretch node | 5.6 % of one core |

## Real recordings

None yet. Add: song, duration, times above, tempo and meter correct?, chords judged by ear.
