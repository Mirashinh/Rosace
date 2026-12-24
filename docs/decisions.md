# Decisions

Newest last. Each entry: what, why, and what else was considered.

### 1. One canonical decoded file
MP3 decoders handle start padding differently, by tens of milliseconds. If the browser and
the model each decoded the original, beats would sit beside the sound. *Cost:* about 13 MB
per minute (measured on dense noise-like audio). *Alternative:* measure and correct the offset per decoder; fragile.

### 2. Signalsmith Stretch in one AudioWorklet
Pitch-preserving speed, native loops and many channels on one clock. *Alternatives:*
`<audio preservesPitch>` (loose loops, and one player per stem would drift);
SoundTouch (not compared by ear).

### 3. The app computes the playback position itself
The library's reported time includes its own latency and arrives ten times a second. Doing
the arithmetic from the schedule is exact and smooth. Measured within 1 ms of the sound.

### 4. One subprocess per analysis
Memory returns to the system, crashes stay contained, cancelling is a kill, and conflicting
dependencies can be isolated later. *Cost:* a second or two of start-up. *Alternative:*
threads in the server; PyTorch cannot be cancelled there and rarely returns all its memory.

### 5. CPU instead of the GPU for both current models
They are small. On MPS the first call costs more than the whole CPU run, and every run is a
fresh process. Larger models (Demucs, MuScriptor) should be measured again.

### 6. ChordMini is vendored, not installed
Upstream is not a package and pins old libraries. Three network files are copied unchanged
except for imports. The rest is ours, and matches upstream on every frame.

### 7. Chord frames are centred
librosa centres frame *i* on *i* x hop. Upstream labels it as starting there, which is half a
frame (46 ms) late. A tone changing at known times showed 8 ms median error with the
correction and 38 ms without.

### 8. Smoothing is a view
Required by the project owner. Raw scores are stored; levels are computed on request.
Upstream deletes chords under half a second and leaves holes; we merge them into the longer
neighbour, and only in the smoothed view.

### 9. Tempo averages the intervals near the median
Beat This! reports on a 20 ms grid, so the median alone reads 96 BPM as 97.

### 10. SQLite plus files, no ORM
Four tables and short queries. Audio and arrays stay on disk where they can be inspected.

### 11. Weights are pinned by SHA-256 and loaded with `weights_only=True`
A PyTorch checkpoint can contain code. This mode refuses anything but tensors.

### 12. ffmpeg may only open four audio formats
Playlist files can make ffmpeg read other files or URLs. A format allow-list prevents it.
