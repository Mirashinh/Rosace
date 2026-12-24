# PROJECT — GuitarAI
## Development of a Local AI-Powered Guitar Learning Application

You are acting as a senior Machine Learning Engineer, Music
Information Retrieval researcher, audio DSP engineer, software
architect and experienced full-stack developer.

Your objective is to help me build a functional, beautiful,
local-first AI-powered guitar learning application.

We are starting from an empty repository.

I want to build a working product immediately while keeping
the architecture modular enough for future AI research and
model improvements.

Do not spend weeks building a research framework before
delivering something usable.

# 1. PERSONAL CONTEXT

I am a first-year Data Science & Artificial Intelligence
student at Leiden University.

I have experience with Python, object-oriented programming,
Git, APIs and AI agent architecture.

I am also a guitarist, and my long-term objective is to
specialize in AI applied to music.

I want to understand the important architectural decisions
behind this application.

Explain significant engineering decisions in accessible
language as we progress, including why particular technologies
are appropriate.

Avoid explaining every individual line of code.

# 2. HARDWARE AND CONSTRAINTS

My machine:

- MacBook Pro M5
- 24 GB unified memory
- Apple Silicon ARM64
- macOS
- Homebrew available
- No NVIDIA GPU
- No CUDA

Requirements:

- Local-first application.
- Free local inference.
- No mandatory paid APIs.
- No cloud infrastructure.
- No mandatory user accounts.
- No model training for the initial MVP.
- No external upload of user audio.
- Apple Silicon optimization.
- Offline functionality after initial model downloads.
- Replaceable AI models.
- Reproducible installation.
- Persistent caching of analysis results.

Prioritize:

1. Apple MLX when appropriate.
2. PyTorch MPS.
3. Core ML.
4. ONNX Runtime.
5. CPU fallback.

Choose the backend that actually works best for each model.

# 3. PRODUCT VISION

Build an original application combining the most useful
features of:

- Songsterr AI
- Klangio Guitar2Tabs
- Moises
- Strum
- Guitar Pro
- Modern professional audio software

The intended workflow:

1. The user imports a local MP3, WAV, FLAC or M4A recording.
2. The application analyzes the recording locally.
3. AI separates the instruments.
4. AI detects chords, beats and tempo.
5. AI extracts guitar notes and generates tablature.
6. AI identifies strumming patterns when possible.
7. The user learns the song through an interactive player.

The eventual application should support:

- Full-song transcription.
- Isolated guitar transcription.
- Interactive guitar tablature.
- Synchronized chord charts.
- Guitar stem isolation.
- Instrument muting and soloing.
- Playback speed adjustment without pitch change.
- A/B looping.
- Section selection.
- Guitar strumming directions.
- Manual transcription corrections.
- Alternative fingerings.
- Guitar Pro and MIDI export.
- Future expressive technique recognition.
- Future AI-powered guitar coaching.

Only process authorized user-provided recordings.

# 4. DEVELOPMENT PHILOSOPHY

Prioritize a working vertical slice of the application.

The first objective is to import a recording, play it,
analyze it and display real synchronized musical information.

Build the interface early.

Integrate AI models incrementally.

Every milestone should leave the application in a working
state.

Do not implement a massive benchmarking infrastructure
before building the product.

Keep lightweight profiling and model comparison capabilities.

Do not implement unnecessary abstractions.

Do not build microservices.

Do not use LangChain, MCP or autonomous agents during the MVP.

Do not introduce Docker unless technically necessary.

Do not create fake AI functionality.

An unavailable feature should be clearly marked unavailable.

# 5. TECHNOLOGY STACK

Use the following stack unless you identify a concrete
technical reason to change it.

## Backend

- Python 3.11
- FastAPI
- Pydantic
- uv for dependency management
- SQLite
- FFmpeg
- librosa
- soundfile
- NumPy
- PyTorch
- MLX where appropriate
- ONNX Runtime where appropriate

## Frontend

- React
- TypeScript
- Vite
- Tailwind CSS
- Lucide React
- WaveSurfer.js
- alphaTab

Use additional libraries only when justified.

## Communication

A local FastAPI backend communicating with the React
frontend through a well-defined API.

Use background jobs for computationally expensive analysis.

Provide progress updates through polling or Server-Sent
Events.

Keep the backend bound to localhost.

Avoid blocking the user interface during AI inference.

## Future desktop packaging

Keep the architecture compatible with a future Tauri
desktop application.

Do not implement desktop packaging yet.

# 6. AI MODELS — INITIAL SELECTION

The following models have been selected after preliminary
research.

Treat these as preferred candidates, not guaranteed working
dependencies.

Before integrating each model:

- Read its official documentation.
- Inspect its repository.
- Verify actual pretrained weights.
- Verify model and code licenses separately.
- Check Apple Silicon compatibility.
- Inspect dependency requirements.
- Verify inference with actual execution.
- Check whether a better maintained official implementation
  exists.

Prioritize working implementations.

Do not install every model immediately.

## 6.1 Guitar tablature — Guitab E25

Repository:
https://github.com/DanieleMorotti/guitab

Pretrained weights:
https://huggingface.co/danmor/guitab

This is a primary candidate for direct audio-to-tablature
transcription.

Study its implementation of:

- Audio feature extraction.
- CNN and Transformer inference.
- Note onset detection.
- String and fret prediction.
- Beat synchronization.
- Guitar Pro export.
- MPS support.
- Local application architecture.

Determine whether we can integrate its existing inference
pipeline through a Python adapter or isolated subprocess.

Extract intermediate predictions when possible.

Preserve:

- Note onset.
- Note duration.
- Pitch.
- String.
- Fret.
- Confidence when available.

Use E25 as the initial candidate.

Do not copy its entire application blindly.

Respect the non-commercial restrictions of its model weights.

## 6.2 Instrument separation — Demucs MLX

Original repository:
https://github.com/facebookresearch/demucs

Apple Silicon implementation:
https://github.com/lextoumbourou/mlx-demucs

Investigate htdemucs_6s.

Target stems:

- Vocals
- Drums
- Bass
- Guitar
- Piano
- Other

Prefer MLX if six-stem inference is reliable.

Otherwise use the original Demucs implementation with a
compatible backend.

Ensure stems remain synchronized with the original recording.

Preserve stereo audio.

Cache generated stems.

The application must distinguish general guitar isolation
from lead/rhythm guitar separation.

Do not claim to separate lead and rhythm guitars individually
unless an appropriate model actually performs that task.

## 6.3 Chord recognition — ChordMini

Model repository:
https://github.com/ptnghia-j/ChordMini

Reference application:
https://github.com/ptnghia-j/ChordMiniApp

Research:
https://arxiv.org/abs/2602.19778

Prioritize the pretrained BTC-CL model.

Investigate the available 2E1D checkpoint as a lightweight
alternative.

Extract time-aligned chord events including:

- Chord label.
- Start timestamp.
- End timestamp.
- Root.
- Quality.
- Confidence when available.

Initially analyze the original recording.

Later allow comparison with isolated guitar chords.

Study ChordMiniApp for useful implementation ideas involving
synchronized chord visualization and guitar diagrams.

## 6.4 Beat tracking — Beat This!

Repository:
https://github.com/CPJKU/beat_this

Paper:
https://arxiv.org/abs/2407.21658

Start with the small pretrained model if appropriate.

Extract:

- Beat timestamps.
- Downbeat timestamps.
- Global BPM estimate.
- Local tempo variations.
- Measure boundaries.

Preserve the original performance timing.

Do not assume constant tempo.

Do not silently assume a 4/4 time signature.

## 6.5 Multi-instrument transcription — MuScriptor

Official repository:
https://github.com/muscriptor/muscriptor

Weights:
https://huggingface.co/MuScriptor/muscriptor-small
https://huggingface.co/MuScriptor/muscriptor-medium
https://huggingface.co/MuScriptor/muscriptor-large

Native Metal alternative:
https://github.com/DamRsn/muscriptor.cpp

Reference integration:
https://github.com/DamRsn/NeuralNote

Start by validating Small.

Evaluate Medium as the intended default for my M5.

Do not download Large initially.

MuScriptor should eventually provide a second independent
transcription path operating directly on the original mix.

Extract guitar note predictions separately from the other
instruments.

Investigate instrument conditioning and MPS performance.

Keep its predictions independent from Guitab initially.

Later compare the two outputs to identify missing notes
and conflicting predictions.

If Hugging Face license acceptance is required, explain
the necessary manual step and continue developing features
that do not depend on it.

## 6.6 Strumming recognition — Klangio GST

Repository:
https://github.com/Klangio/guitar-strumming-transcription

Inspect the pretrained checkpoint and inference notebook.

Extract:

- Strumming timestamps.
- Upstrokes.
- Downstrokes.
- Chord predictions.
- Confidence when available.

Display synchronized strumming arrows above the appropriate
timeline or tablature position.

Support uncertain directions.

The model is primarily intended for acoustic strumming.

Do not assume equivalent accuracy on electric guitar or
artificially separated stems.

## 6.7 Future models — do not install immediately

Keep these in the model registry for future experimentation.

Basic Pitch:
https://github.com/spotify/basic-pitch

GAPS:
https://github.com/xavriley/hf_midi_transcription
https://huggingface.co/xavriley/midi-transcription-models

Noise2Fret:
https://github.com/RiccardoVib/Noise2Fret
https://arxiv.org/abs/2608.30854

TabCNN GuitarProFX:
https://huggingface.co/cstr/tabcnn-onnx

TART:
https://arxiv.org/abs/2609.11904

Harkn Orchestra:
https://huggingface.co/DavidAkh/Harkn-Orchestra

Open-Fret-Tab:
https://huggingface.co/mylonasc/open-fret-tab

GuitarTab:
https://github.com/MusicGuitarTab/GuitarTab

Advanced source separation:
https://github.com/ZFTurbo/Music-Source-Separation-Training

CREPE:
https://github.com/marl/crepe

These should remain future alternatives unless a primary
model is unavailable or proves unsuitable.

# 7. HYBRID AI ARCHITECTURE

Design the application around three complementary analysis
paths.

## Path A — Global musical analysis

Original recording
→ Beat This!
→ ChordMini
→ Global tempo, beats, measures and harmony.

## Path B — Guitar-specific transcription

Original recording
→ Demucs
→ Isolated guitar
→ Guitab
→ Guitar notes, strings and frets.

The isolated guitar should also be available to the
strumming model.

## Path C — Independent transcription

Original recording
→ MuScriptor
→ Guitar note events
→ Comparison with Guitab predictions.

Initially use Guitab as the main tablature provider.

MuScriptor acts as a secondary source of evidence.

Do not automatically merge contradictory notes until we
have evaluated the reliability of both models.

Eventually implement:

- Temporal alignment.
- Pitch matching.
- Confidence-aware consensus.
- Detection of missing notes.
- Detection of contradictory predictions.
- Physically constrained fingering optimization.

Retain the original outputs from every model.

Never destroy raw predictions during postprocessing.

# 8. MODULAR BACKEND ARCHITECTURE

Every AI model must be replaceable independently.

Define lightweight Python interfaces where useful.

Examples:

- SourceSeparator
- NoteTranscriber
- TabTranscriber
- ChordRecognizer
- BeatTracker
- StrummingDetector
- FingeringSolver
- MusicExporter

Each implementation should convert model-specific output
into our internal typed representation.

Possible implementations:

- DemucsSeparator
- GuitabTranscriber
- MuScriptorTranscriber
- ChordMiniRecognizer
- BeatThisTracker
- KlangioStrummingDetector

Business logic and frontend code must not directly depend
on a particular neural network's internal format.

Avoid excessive inheritance and unnecessary design patterns.

# 9. SHARED MUSIC DATA MODEL

Use Pydantic or dataclasses to represent musical information.

Consider:

- Song
- AudioSource
- AudioStem
- AnalysisJob
- TempoMap
- BeatEvent
- Measure
- ChordEvent
- NoteEvent
- StrumEvent
- FretPosition
- PitchCurve
- TechniqueEvent
- InstrumentTrack
- ModelPrediction
- UserCorrection

Preserve:

- Original timestamps in seconds.
- Start and end timestamps.
- Pitch.
- String and fret.
- Instrument.
- Confidence if available.
- Source model.
- Model version.
- Original prediction.
- Corrected prediction.

Use null when confidence is unavailable.

Do not invent confidence scores.

Use a common time coordinate system across all analyses.

Preserve both performance timing and quantized musical timing.

Do not use MIDI as the only internal representation.

Design the schema so that future bends, slides, alternate
tunings, capo positions and expressive techniques can be added
without rewriting the entire application.

# 10. FRONTEND DESIGN

The application should feel like polished professional music
software.

Design an original visual identity inspired by the usability
of modern DAWs, Moises, Guitar Pro and premium desktop
applications.

I want a visually impressive prototype from the beginning.

## Visual direction

- Dark charcoal background.
- Slightly lighter editing surfaces.
- Warm off-white typography.
- A restrained accent color.
- Subtle colored audio waveforms.
- Professional typography.
- Compact and precise spacing.
- Thin separators.
- Clear visual hierarchy.
- Smooth, functional transitions.
- High information density without clutter.
- Desktop-first layout optimized for macOS.

Avoid:

- Generic SaaS dashboard design.
- Excessive rounded cards.
- Purple AI gradients.
- Excessive glassmorphism.
- Giant marketing headings.
- Random decorative elements.
- Fake analytics.
- Excessive empty space.
- Emoji-based interface icons.

Use appropriate Lucide icons.

## Main workspace

### Left sidebar

- Application identity.
- Import recording button.
- Music library.
- Recently opened recordings.
- Analysis status.
- Settings.

### Top transport bar

- Current recording title.
- Play and pause.
- Previous and next measure.
- Current time and total duration.
- Playback speed.
- Loop mode.
- BPM.
- Volume.

### Timeline

Use WaveSurfer.js:
https://github.com/katspaugh/wavesurfer.js

Features:

- Real waveform visualization.
- Zoom.
- Seeking.
- Draggable playhead.
- A/B loop regions.
- Beat markers.
- Measure markers.
- Chord labels.
- Analysis progress.

### Main transcription area

Use alphaTab:

https://github.com/CoderLine/alphaTab
https://www.alphatab.net/

Features:

- Six-string guitar tablature.
- Measure numbers.
- Synchronized cursor.
- Active measure highlighting.
- Chord names.
- Future strumming arrows.
- Horizontal or page-based viewing if supported.
- Zoom controls.

The tablature should occupy the majority of the useful
workspace once transcription is available.

### Mixer

Provide a collapsible mixer with:

- Original recording.
- Guitar.
- Bass.
- Drums.
- Vocals.
- Piano.
- Other instruments.

Each available stem should support:

- Mute.
- Solo.
- Volume adjustment.

Avoid playing the original full mix and reconstructed stems
simultaneously by default, which would duplicate the signal.

### Analysis panel

A collapsible panel displaying:

- Available analysis modules.
- Current model.
- Analysis progress.
- Processing time.
- Errors.
- Reanalyze options.

Do not overwhelm normal users with technical information.

## Empty state

When no recording is imported, display a clean, intentional
import screen with drag-and-drop support.

Do not use fake song data to pretend the application works.

# 11. AUDIO ENGINE

Prioritize synchronization and audio quality.

Implement:

- Playback.
- Pause.
- Seeking.
- Accurate current timestamp.
- Waveform synchronization.
- Playback speed adjustment.
- Pitch-preserving time stretching.
- A/B loop selection.
- Volume controls.

Evaluate appropriate browser audio technologies, including
Web Audio API and supported pitch-preserving playback methods.

Use a single authoritative playback clock.

Do not create independent unsynchronized players for each
audio stem.

When stems are available, ensure synchronization is preserved
during:

- Playback.
- Seeking.
- Looping.
- Speed changes.
- Muting and soloing.

The original audio or synchronized stems should remain the
authoritative playback source.

The tablature cursor should follow the actual recording.

Do not play synthesized alphaTab audio simultaneously with
the original audio unless explicitly requested.

# 12. STORAGE AND CACHING

Use SQLite for persistent metadata.

Use the filesystem for:

- Imported audio.
- Generated stems.
- Model weights.
- Analysis outputs.
- Exported tablatures.

Implement incremental caching.

Cache keys should include:

- Source content hash.
- Model identifier.
- Model version.
- Checkpoint hash when available.
- Inference configuration.
- Relevant upstream artifact hashes.

Reopening an analyzed song must not trigger unnecessary
inference.

Changing the chord model must not require repeating source
separation.

Users should be able to rerun a specific analysis component.

Heavy models should run sequentially when necessary to avoid
exceeding available unified memory.

Avoid loading all neural networks at startup.

Use lazy initialization and release model memory when
appropriate.

# 13. RECOMMENDED PROJECT STRUCTURE

Use this as a starting point and simplify it when appropriate.

guitar-ai/
    CLAUDE.md
    README.md
    .gitignore

    backend/
        pyproject.toml
        src/
            guitar_ai/
                api/
                core/
                audio/
                models/
                pipelines/
                storage/
                export/
                evaluation/
        tests/

    frontend/
        src/
            components/
            features/
            hooks/
            services/
            types/
            styles/

    scripts/

    docs/
        architecture.md
        model_registry.md
        decisions.md
        roadmap.md
        benchmarks.md

    data/
        library/
        cache/
        stems/
        analysis/
        exports/

    weights/

Do not create empty placeholder modules unnecessarily.

Create functionality progressively.

Keep dependencies, weights, recordings and generated artifacts
out of Git.

# 14. DEVELOPMENT ROADMAP

Work in the following order.

## Milestone 0 — Technical validation

- Inspect my machine and current directory.
- Verify development tools.
- Check available memory and disk space.
- Verify Guitab, Beat This!, ChordMini and Demucs repositories.
- Verify their pretrained weights and dependencies.
- Identify potential dependency conflicts.
- Validate a minimal inference path as early as possible.
- Create the model registry.

Keep this milestone short.

Do not spend days researching every possible model.

## Milestone 1 — Functional music player

Build the first usable application.

Implement:

- React and TypeScript frontend.
- FastAPI backend.
- Professional dark interface.
- Local recording import.
- Persistent library.
- Real audio playback.
- Waveform rendering.
- Seeking.
- Playback speed control.
- A/B looping.
- Volume control.
- Backend health endpoint.
- One simple command to start the application.

At the end of this milestone, I should be able to use the
application as a basic guitar practice player.

## Milestone 2 — First real AI features

Integrate Beat This! and ChordMini.

Implement:

- Real beat detection.
- BPM estimation.
- Downbeat detection.
- Real chord recognition.
- Synchronized chord timeline.
- Active chord display.
- Previous and next measure navigation.
- Persistent result caching.
- Background progress reporting.

At this stage, the application should provide a useful local
alternative to a basic chord-learning application.

## Milestone 3 — Guitar isolation

Integrate Demucs.

Implement:

- Six-stem separation when supported.
- Guitar isolation.
- Mixer controls.
- Instrument solo and mute.
- Synchronized stem playback.
- Cached stem storage.

## Milestone 4 — Automatic guitar tablature

Integrate Guitab E25.

Allow the user to select:

- Original guitar recording.
- Automatically isolated guitar stem.

Implement:

- Real tablature generation.
- alphaTab rendering.
- Synchronized playback cursor.
- Measure selection.
- Tablature zoom.
- Guitar Pro export when supported.

At the end of this milestone, the user must be able to
import a complete recording, isolate its guitar and obtain
a first automatically generated tablature.

## Milestone 5 — Advanced transcription

Integrate:

- MuScriptor Small and Medium.
- Klangio Strumming.

Implement:

- Independent multi-instrument transcription.
- Comparison against Guitab.
- Strumming directions.
- Confidence visualization where meaningful.
- Detection of conflicting predictions.

## Milestone 6 — Intelligent correction

Investigate:

- Dynamic programming.
- Viterbi fingering optimization.
- Physical playability constraints.
- Consensus between models.
- Alternative fingerings.
- Manual corrections.
- Continuous pitch analysis.
- Guitar technique recognition.

Do not implement advanced model fusion before establishing
the quality of individual model predictions.

# 15. TESTING AND PERFORMANCE

Use pytest for backend tests.

Use appropriate frontend testing tools and browser-based
verification.

Test:

- Recording import.
- Supported audio formats.
- Audio duration.
- Stereo preservation.
- Seeking.
- Loop boundaries.
- Playback speed.
- Stem synchronization.
- Timestamp alignment.
- Cache invalidation.
- Model adapter contracts.
- Backend error handling.
- Application restart persistence.
- Missing dependencies.
- Model download failures.

For each actual AI inference, measure:

- Model loading time.
- Processing time.
- Audio duration.
- Execution backend.
- Memory consumption when measurable.
- Real-time factor.

Keep a lightweight benchmark document.

Do not invent accuracy results.

Do not confuse model agreement with ground-truth accuracy.

When authorized musical recordings are unavailable, complete
independent development and ask me for a suitable input file
when required.

Visually inspect the actual rendered interface where browser
testing is available.

Check for overflow, clipping, broken controls and poor contrast.

# 16. SECURITY AND DEVELOPMENT RULES

- Inspect third-party dependencies before executing unfamiliar
  installation scripts.
- Use isolated Python environments.
- Do not modify my global Python environment.
- Do not use sudo.
- Prefer official model sources.
- Prefer Safetensors and ONNX where available.
- Treat untrusted pickle checkpoints cautiously.
- Never expose Hugging Face credentials.
- Never commit secrets.
- Do not upload my recordings.
- Do not use paid APIs.
- Do not automatically download every model.
- Do not install unrelated software.
- Do not make destructive changes.
- Do not train models without explicit authorization.
- Respect model and weight licenses.
- Do not silently substitute fake functionality.
- Document compatibility problems honestly.

If a dependency fails, investigate reasonable alternatives
and continue independent work.

# 17. DOCUMENTATION AND PERSISTENT CONTEXT

Create and maintain:

## CLAUDE.md

Persistent project instructions for future sessions.

Include:

- Project objectives.
- Architecture.
- Hardware constraints.
- Coding conventions.
- Current milestone.
- Important commands.
- Model integration rules.
- Decisions already made.

## README.md

Include installation and startup instructions.

## docs/model_registry.md

For each model track:

- Official repository.
- Weight source.
- License.
- Purpose.
- Compatibility.
- Installation status.
- Actual inference status.
- Limitations.

## docs/decisions.md

Record important architectural decisions, their reasoning
and alternatives considered.

## docs/roadmap.md

Track completed features, current work and future objectives.

Keep documentation synchronized with actual implementation.

# 18. START NOW

Begin by inspecting the repository and my machine.

Perform the short technical validation described in
Milestone 0.

Present a concise implementation plan.

Then proceed immediately with Milestone 1.

Build the actual application, install necessary project-local
dependencies, run it, test it and inspect the interface.

Continue into Milestone 2 once Milestone 1 is functional.

Our first major deliverable is a polished local application
where I can:

1. Import my own recording.
2. See its waveform.
3. Play and pause it.
4. Adjust playback speed.
5. Select a loop.
6. Analyze its real tempo and chords.
7. See synchronized musical information.

Do not stop after generating a project skeleton or writing
a plan.

Work autonomously until these milestones are implemented
and tested or a genuine external blocker requires my input.

Keep later milestones documented for subsequent sessions.

At the end, explain:

- What you implemented.
- How to launch the application.
- What actually works.
- What remains unverified.
- How the architecture works.
- Which files I should study.
- What we should implement next.

Remember that this project is both a real application and
a long-term learning opportunity for an aspiring AI engineer.

---

# ADDENDUM — Persistent context files

Before implementation, save the complete project specification
from my initial prompt into PROJECT_SPEC.md.

Create a concise CLAUDE.md containing only persistent architectural
decisions, coding conventions, hardware constraints and development
instructions.

Maintain a ROADMAP.md tracking implementation progress.

Reference PROJECT_SPEC.md from CLAUDE.md and read it when needed
rather than loading the entire specification every session.

Keep CLAUDE.md under 150 lines.
