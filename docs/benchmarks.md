# Measurements

MacBook Pro M5, 24 GB. Except for the last section, these are costs and timing checks on
**nonmusical test signals**. No accuracy on real music has been measured yet.

Commercial recordings that served as tests are not named. Song 1 is soft pop with a full band (204 s; the
"third song" in the first tables), song 2 a freely timed guitar song (361 s; B in the first tables), song 3 pop
without a real guitar part, and song 4 a fingerstyle cover.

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
| Metronome against recorded output, 0.5x to 1x and looped | on the detected beat within about 1 ms (detection itself was 5-20 ms late) |
| Pitch of a 440 Hz tone | 440.3 Hz at 1.5x, 440.7 at 0.5x, 441.4 at 0.25x (5 cents) |
| Six stereo stems through one stretch node | 5.6 % of one core |

## Real recordings

Two songs, 2026-12-24. Nobody has compared them with a chart or judged them by ear yet, so
the lower table shows how *consistent* the output is, not how *correct*.

| | A: steady, swing, 252 s | B: soft and freely timed, 361 s |
|---|---|---|
| Beat This!: load + process, memory | 0.4 + 1.5 s, 581 MB | 1.3 + 2.2 s, 722 MB |
| ChordMini: load + process, memory | 0.4 + 1.1 s, 682 MB | 0.4 + 2.3 s, 815 MB |

| | A | B |
|---|---|---|
| Typical tempo, 10th to 90th percentile | 204 BPM, 203-205 | 92 BPM, 81-97 |
| Full bars with the usual 4 beats | 90 % | 51 % |
| Raw chords, Standard, Simple, Beginner | 271, 164, 149, 83 | 177, 126, 89, 77 |

- A: bars are regular from about 0:30 to 3:50. The intro and ending have doubled beats.
- B: 1:30 to 3:20 is mostly regular. The intro is tracked at about 60 BPM and later parts at
  85-97. From about 4:00 to 5:00 many bars have 2 beats while chords last about 8 beats, which
  suggests half bars. No beats at all between 4:52 and 5:01.
- B exposed a bug: a window with half short and half long beat gaps gave an undefined tempo and
  hid the "tempo varies" flag. Fixed in `_typical_gap`, with a test.

### Beat This! small0 or final0

Same two songs, same adapter, CPU, one process per run. No ground truth: "irregular" means a bar
without the song's usual 4 beats, which could in principle be genuine.

| | A, small0 | A, final0 | B, small0 | B, final0 |
|---|---|---|---|---|
| Irregular bars, main part (A 0:30-3:55, B 1:00-4:50) | **0 of 174** | 19 of 184 | 32 of 101 | **6 of 91** |
| Usual 4 beats, whole song | 90 % | 80 % | 51 % | 73 % |
| Uneven beat gaps, whole song | 43 | 20 | 52 | 23 |
| Chord changes on a bar start (chance) | 57 % (24 %) | 59 % (27 %) | 30 % (13 %) | 34 % (12 %) |
| Processing time, memory | 1.5 s, 573 MB | 2.2 s, 736 MB | 2.1 s, 688 MB | 3.1 s, 855 MB |

- final0 repairs nearly all the half bars in B from 4:00 to 5:00.
- final0 adds runs of 2-beat bars in A at 1:53-1:59 and 3:28-3:40. They come in pairs that fill
  a normal bar, so they are probably half bars. Its downbeat scores there are only 0.5-0.8.
- Tempo barely differs (A 204 and 204 BPM, B 92 and 92). Neither settles 102 or 204 for A.
- Neither handles the free intro and ending of B, or finds beats from 4:52 to 5:01.
- MPS gives final0 the same beat and downbeat counts, and saves about a second on B.

### Steady beats, before and after

Same songs. "Usual" is the share of full bars with 4 beats: regularity, not correctness. The ratio
says how much more often chord changes (another model) fall on a bar line than by chance.

| | Usual, detected | Usual, steady | Ratio, detected | Ratio, steady |
|---|---|---|---|---|
| A, small0 | 90 % | 99 % | 2.5 | 2.4 |
| A, final0 | 80 % | 96 % | 2.4 | 2.4 |
| B, small0 | 51 % | 91 % | 2.4 | 2.8 |
| B, final0 | 73 % | 95 % | 2.9 | 3.2 |

The shortest gap between beats goes from 0.08 s to 0.22 s in A and 0.42 s in B.

Counting through silences came later. A third song (soft pop, 204 s) has one of about 5 s: it was a
2-beat bar and is now the end of one bar and a whole one, at the same places with both models, and
all its full bars have 4 beats. B with small0 went from 91 % to 88 %, B with final0 from 95 % to
96 %; A is unchanged.

### Even click

Distance between the even click and the detected beats, and how much the click interval changes from
one beat to the next (median).

| | Sections | Distance, median | Distance, 95 % below | Interval change, played | even |
|---|---|---|---|---|---|
| A | 5 | 8 ms | 34 ms | 20 ms | under 1 ms |
| B, final0 | 16 | 32 ms | 97 ms | 20 ms | under 1 ms |
| Third song, final0 | 3 | 14 ms | 57 ms | 20 ms | under 1 ms |

## Video in time with the sound

Measured in the browser on a 121 Hz display with a 30 fps flash-and-beep clip: how long ago each
frame was due when it appeared. At 30 fps a perfect player scores between 0 and 33 ms.

| Situation | Median | Worst |
|---|---|---|
| Normal speed | 25 ms | 28 ms |
| 50% | 28 ms | 38 ms |
| 150% | -5 ms | -11 ms |
| After a seek | 24 ms | 27 ms |
| 2-second loop | 22 ms | 58 ms, just after each jump |

This compares the picture with the audio engine's clock, not with a microphone at the speaker.

## Separating instruments

Three real songs through the app, Demucs `htdemucs_6s` on MPS. Peak memory is of the process.

| Recording | Process | Speed | Peak memory |
|---|---|---|---|
| 204 s | 9.4 s | 22x real time | - |
| 361 s | 17 s | 22x real time | 2.3 GB |
| 817 s | 38 s | 22x real time | 3.6 GB |

One 204 s song, whole process including start-up: PyTorch MPS 10.9 s, `demucs-mlx` 5.9 s.
On a 40 s excerpt, difference from PyTorch on CPU: MPS 103 to 126 dB, MLX 28 to 62 dB (higher is
closer). Stored stems take about 18 MB per minute.

In the browser: 0.4 s to load the stems of a 204 s song and 1.6 s for 817 s, no gap in the recorded
output while they are swapped in, and no dropouts at 100% and 50% speed. None of this says how
*clean* the separation sounds.

## Guitab E25 on one separated guitar

A trial before Milestone 4, on song 1 (204 s, guitar with a full band). There is no correct
tab to compare with, so these figures say whether the notes *fit the sound*, not whether they are
right. Code `b2537dc`, weights `883d88c`, threshold 0.45 (the model's own).

| | Separated guitar | Full recording |
|---|---|---|
| Notes found | 1019 | 1487 |
| Pitch clearly present in the separated guitar | 91% (wrong notes: 22%) | 71% (24%) |
| Pitch belongs to the chord ChordMini found | 86% (chance: 32%) | 83% (32%) |
| Starts on an attack of the guitar | 76% | 49% |
| Attacks that got a note | 91% | 87% |
| Note groups stretching over more than 4 frets | 19 of 238 | 61 of 341 |

It takes about 3 s, and MPS and CPU give identical notes. Transcribe the separated guitar, not the
full recording. "Clearly present" means over 6 dB louder than the neighbouring semitones. An octave
error can pass both pitch checks, and none of them tests the choice of string.

**Judged by ear by the project owner: not good enough.** Many notes are missing and the rhythm is
not always right.

## What separation costs Guitab

A solo guitar recording was mixed with a band without guitar, so the guitar is known. The reference
is what Guitab hears in the clean guitar (601 notes in 120 s). This isolates the loss caused by the
band and by separation; Guitab's own mistakes on clean guitar come on top.

| Guitar 8 dB below the band, as in song 1 | Found | Right | F1 |
|---|---|---|---|
| Demucs guitar | 67% | 75% | 0.71 |
| Same, threshold 0.25 instead of 0.45 | 77% | 53% | 0.63 |
| Guitar made louder: the rest at -24 / -18 / -12 dB | 67 / 63 / 56% | 65 / 54 / 43% | 0.66 / 0.58 / 0.48 |
| Full mix | 26% | 22% | 0.24 |
| Simulated separator, 3.8 dB cleaner than Demucs | 82% | 88% | 0.85 |

Keeping some of the band does not help: Guitab learned from solo guitar only. Notes are missing
rather than mistimed (3% are 50 to 150 ms off). A cleaner separator is the most promising step.
MVSEP reports 9.05 dB for BS-RoFormer SW on guitar and 5.22 dB for this Demucs, hence the 3.8 dB.
The last row is a simulation with that much less error, not a test of that model.

## BS-RoFormer SW against Demucs

Tried in a temporary folder and **not part of the app**: its licence is unclear. Checkpoint
`24e7d35e…`, model code from Music-Source-Separation-Training `749d161` (MIT).

| Known guitar, 8 dB below the band | Guitar SDR | Notes found | Right | F1 |
|---|---|---|---|---|
| Demucs | 10.2 dB | 67% | 75% | 0.71 |
| BS-RoFormer SW | 14.5 dB | 73% | 88% | 0.80 |
| BS-RoFormer SW, threshold 0.35 | | 80% | 84% | 0.82 |

At 3 dB below the band F1 goes from 0.78 to 0.85. Mixing the band back in at -30 dB does not help.
The model needs 139 s for a 204 s song on MPS, against about 10 s for Demucs.

Song 1 went from 1019 to 643 notes, and 518 old notes disappeared. At the pitch of 334 of
them another instrument is louder than the guitar, mostly after 1:00 when more instruments join, so
they were probably not guitar. At the other 184 the guitar is the loudest: some of those may be
real notes that are now missing.

## MuScriptor Medium against Guitab

A trial, not part of the app. MuScriptor 0.4.0, weights `ac80adbd…` (CC BY-NC 4.0, licence accepted by
the project owner), MPS, about 6 times faster than real time. It gives pitch and time, no strings or frets.

Known guitar, 8 dB below the band. "Found" counts notes that both models hear in the clean guitar,
"wrong" those that neither hears there. The separated guitar comes from BS-RoFormer SW unless noted.

| | Notes | Found | Not wrong | F1 |
|---|---|---|---|---|
| Demucs, Guitab | 542 | 77% | 79% | 0.78 |
| Guitab | 569 | 87% | 90% | 0.88 |
| MuScriptor | 526 | 88% | 94% | 0.91 |
| Guitab or MuScriptor | 700 | 94% | 87% | 0.91 |
| Guitab and MuScriptor agree | 395 | 82% | 99% | 0.90 |
| MuScriptor on the full mix | 1243 | 46% | 22% | 0.30 |

The last row is unfair to MuScriptor: the mix is two unrelated songs, not music as it was trained on.

Song 1, a real song. A sixteenth lasts 175 ms, so random notes would be within 35 ms 40% of the time.

| | Notes | Clear in the guitar | Within 35 ms of a sixteenth |
|---|---|---|---|
| Demucs, Guitab | 1019 | 80% | 84% |
| Guitab | 643 | 97% | 81% |
| MuScriptor | 610 | 98% | 89% |
| Guitab or MuScriptor | 681 | 97% | 86% |
| Guitab and MuScriptor agree | 527 | 99% | 92% |
| MuScriptor on the full song | 968 | 85% | 91% |

In the full song MuScriptor also reports 203 trumpet and 99 string notes: instruments the first
version partly wrote down as guitar. Of 182 notes that the new separator might have lost, it hears
13 in the separated guitar and 25 in the full song.

## Tabs in the app

The combination rule, on the known guitar (F1; found / not wrong):

| Guitar from | Guitab alone | Every note of both | Lone MuScriptor notes need a trace of 0.2 |
|---|---|---|---|
| Demucs, 8 dB below the band | 0.79 | 0.68 (92% / 54%) | 0.77 (90% / 68%) |
| BS-RoFormer SW, 8 dB below | 0.88 | 0.91 (94% / 89%) | 0.92 (92% / 91%) |
| Demucs, 3 dB below | 0.87 | 0.85 (96% / 76%) | 0.89 (95% / 83%) |
| BS-RoFormer SW, 3 dB below | 0.92 | 0.94 (97% / 91%) | 0.94 (96% / 93%) |

Time for whole songs, from the button to the finished tab:

| Song | Separation | Guitab | MuScriptor | Total |
|---|---|---|---|---|
| 204 s, BS-RoFormer SW | 65 s | 2 s | 16 s | 87 s |
| 361 s, Demucs | 21 s | 3 s | 43 s | 67 s |

Rhythm, strings and frets have not been compared with a correct tab.

## Why the first tabs were worse than Guitab

Song 1 from the Demucs guitar. The referee is what Guitab and MuScriptor hear in the cleaner
BS-RoFormer SW guitar, which is a better guess, not the truth.

| | 0:00 to 1:00, few instruments | 1:00 to the end, full band |
|---|---|---|
| Guitab | found 88%, not wrong 78% | found 81%, not wrong 45% |
| First combination | 91%, 76% | 89%, 39% |
| Only what both hear (now) | 87%, 95% | 77%, 62% |

The first combination also moved 113 of Guitab's 1019 notes to another string (now 8 of the notes it
keeps, and 20 in "Guitab only"), and wrote accidental triplets and short rests.

The known-guitar test did not show this, because its band has no instrument that sounds like a
guitar: there the first combination scored better (F1 0.83 against 0.80).

## From notes to tab

Song 1 with BS-RoFormer SW. The notes of the listening file the owner liked, against the tab.

| | Tab before | Tab now |
|---|---|---|
| Notes of the listening file missing from the tab | 50 of 676 | 35 of 676, 27 of them shorter than 60 ms |
| Moved in time to fit the grid, median | 20 ms | 20 ms |
| Leaps of the hand over 4 frets | 29 | 10 (Guitab's own strings: 33) |

Missing before: the first chord of the song, struck 10 ms before the first detected beat, and an A7
that only MuScriptor heard. The written tab played by the app: on time within 1 ms at 15 checked
moments at 100% and 50% speed, all pitches right.

## GAPS, the note detector of yt-guitar-tabs

Would the method of [yt-guitar-tabs](https://github.com/AbhiramDwivedi/yt-guitar-tabs) (`6899f41`, MIT)
give better tabs? It finds notes with the GAPS guitar checkpoint and places them on strings with its
own search. Its cloud review was left out. Measured 2026-12-25.

Three known guitars of 90 s, 3 and 8 dB below a band without guitar. A and B have the band of the
earlier tests; C has the band of song 1, with trumpets and strings. "Missing": heard by at least
two of four models in the clean guitar, but not in the tab. "Wrong": none of the four hears it there.
The fourth model, Basic Pitch, is only a referee. Settings were tuned on A. Both volumes are added up.

| Missing / wrong notes | A | B | C | Song 1 |
|---|---|---|---|---|
| **Demucs** Guitab | 278 / 141 | 554 / 209 | 276 / 264 | 145 / 476 |
| MuScriptor | 200 / 442 | 412 / 349 | 258 / 212 | 110 / 726 |
| GAPS | 211 / 144 | 487 / 173 | 215 / 313 | 104 / 454 |
| Current tab | 341 / 41 | 699 / 44 | 386 / 53 | 188 / 216 |
| GAPS instead of Guitab | 288 / 35 | 639 / 44 | 331 / 86 | 165 / 237 |
| Any two of the three | 212 / 62 | 442 / 85 | 223 / 150 | 96 / 377 |
| Best rule with all three | 241 / 36 | 545 / 53 | 246 / 126 | 113 / 313 |
| **BS-RoFormer SW** Guitab | 235 / 60 | 526 / 139 | 231 / 49 | 90 / - |
| MuScriptor | 214 / 73 | 327 / 136 | 199 / 30 | 63 / - |
| GAPS | 189 / 16 | 449 / 119 | 179 / 17 | 44 / - |
| Current tab | 135 / 95 | 201 / 211 | 102 / 74 | 37 / - |
| GAPS instead of Guitab | 160 / 56 | 234 / 204 | 157 / 40 | 38 / - |
| Any two of the three | 190 / 7 | 374 / 54 | 178 / 9 | 39 / - |
| Best rule with all three | 123 / 48 | 205 / 208 | 94 / 42 | 31 / - |

For song 1 the reference is the BS-RoFormer SW guitar itself, so "wrong" cannot be counted there.
Best rule, Demucs: two of three, a GAPS attack of at least 0.4, and at least 0.1 if only the other two
hear it. Best rule, BS-RoFormer SW: every note, unless GAPS hears no trace of it (below 0.005). That
last limit was chosen after B and C had been seen, so its results there are a little flattering.

- GAPS is the best single model. It still mistakes trumpets for guitar.
- With Demucs, a fifth to two fifths fewer notes are missing, but more are wrong wherever other
  instruments play melodies. No setting was better on both counts everywhere.
- With BS-RoFormer SW the gain is in doubtful notes. Judged by Basic Pitch alone, which has no part in
  any tab, 9 to 28% fewer notes are unconfirmed and the number missing is the same within 5%, except
  on the song, where it falls from 168 to 152.
- GAPS places attacks most evenly: the middle half of its starts lies within 8 to 13 ms, against 17 to
  21 ms for MuScriptor. After rounding to sixteenths this makes no difference to the written rhythm.
- One fault of the current tab: at 0:17.8 of song 1 an A7 is rolled over 0.35 s. Guitab, GAPS and
  Basic Pitch hear that; MuScriptor reports one block 0.1 s early, and the tab contains both.

**Not integrated.** The bar was fewer missing and not more wrong notes everywhere, and it is not met.
The owner can compare both by ear in `data/exports/`, "Tab test - current" and "Tab test - new" (first
90 s: 239 and 235 notes, 220 of them the same).

GAPS takes 23 s for a 204 s song, start-up included, on CPU or MPS (other work was running), and gives the
same notes on both.

### Its fingering against ours, on the same notes

| | Hand travel, frets | Leaps over 4 frets | Same pitch on another string within 6 s |
|---|---|---|---|
| Song 1, 641 notes: ours | 66 | 2 | 44 |
| Ours without Guitab's strings | 43 | 2 | 15 |
| Theirs | 59 | 2 | 39 |
| Song 2, 2226 notes: ours | 278 | 14 | 247 |
| Ours without Guitab's strings | 276 | 12 | 205 |
| Theirs | 516 | 27 | 465 |

An easy fingering is not proof of the right one. Without Guitab the E minor chord of bars 1, 25, 29 and
33 moves from the 7th fret to the 2nd: the sound of the string is then ignored. Their repository
has 93 notes with the fingering its players wrote down, without audio. Theirs gets 27 of 57 and 36 of
36 right; ours, without Guitab, 19 and 36. With the detector's wrong notes left in: 28 and 34 against 23
and 17. If Guitab is ever dropped, their search is the better start.

## Strumming with Klangio

**Same as the original.** On 47 s of the song 1 guitar, the reduced network and the original code
give identical stroke scores. All 927 strokes that the original finds in song 2 are found
here at the same time; 16 pairs of a down and an up within 50 ms are joined.

**Time.** On the CPU 12 s for 204 s and 21 s for 361 s, plus 0.4 s to load and 1.4 GB of memory. MPS is
slower (18 s and 32 s).

**Known strokes.** Synthetic strings at 0.3 s intervals, 70 strokes, struck 8 to 30 ms apart. "Right"
is the share of the strokes found with the right direction:

| Pattern | Found | Right |
|---|---|---|
| Down and up in turn, starting with either | 90 to 100% | 100% in 10 of 12 cases, 67% and 76% in the slowest strums |
| Random directions | 80 to 99% | 44 to 66% |
| Only down | 87 to 99% | 52 to 69% |
| Only up | 70 to 100% | 0 to 51% |
| Picked single notes | 99%, as strokes | not strokes at all |

So the model expects the usual alternation. Synthetic strings are not a guitar, and it may do better on
a real one; that is not measured here.

**What separation costs.** 120 s of the solo guitar of song 2 mixed with a band without
guitar. The reference is what the model hears in the clean guitar, not the truth. Strummed bars only,
103 strokes:

| | Found | Not invented | Direction reversed |
|---|---|---|---|
| Full mix, guitar 8 dB below the band | 60% | 55% | 34% |
| Demucs, 8 dB / 3 dB below | 82 / 88% | 88 / 93% | 25 / 24% |
| BS-RoFormer SW, 8 dB / 3 dB below | 83 / 86% | 95 / 95% | 14 / 10% |

On the Demucs guitar, reversed strokes score as high as the others: 72% agree overall, and between 65
and 82% in every range of scores. A threshold would not help.

**On the three songs:**

| | Strokes reported | Shown | Bars that count as strummed |
|---|---|---|---|
| Song 2 (solo guitar) | 911 | 89 | 13 of 122: 45, 61, 77-78, 85-87, 93-94, 96, 101-103 |
| Song 1, BS-RoFormer SW | 282 | 17 | 3 of 63: 39-40, 47 |
| Song 1, Demucs | 403 | 0 | none: the tab misses the chords of bar 47 |
| Song 3 (no guitar) | 1 | 0 | none |

In the strummed bars of song 2 43 of 46 strokes on a beat go down, and 32 of 41 between beats
go up. The model does not know the beats, so this is a good sign, but the expected alternation would
look the same. Bar 47 of song 1 is six down strokes in eighths and then down, up, down, up.
Bars 39 and 40 hold a few separate chords, which may just as well be plucked. **Nobody has checked any
of this by ear or by watching a hand.**

## Tuning and capo

The automatic tabs of both guitar songs are identical to those before this change, with both readings
and both ways to read the beats. Changing the tuning recomputes a 361 s tab in 0.2 s. "Half step down"
with a capo on fret 1 gives the same tab of song 1 as standard tuning, as it should. A Guitar Pro
file saved from the app and read back has the tuning, the capo, the strokes and the right pitches. No
recording in another tuning than standard or Drop D was available.

## Fine-tuning Guitab on separated guitars

Can Guitab E25 learn to cope with a guitar taken out of a band? One night, 2026-12-25. The aim was a 10%
better note F1 on separated guitars, without losing more than a point on clean guitar. **Not reached.**

GuitarSet guitars (true labels) were mixed 3 dB above to 10 dB below bands without guitar, and separated
again with the app's own Demucs and BS-RoFormer SW. Bands: MUSDB18, and winds, strings and keys from
ChoraleBricks, QuartSet and BabySlakh. The test uses a player (05) and bands never trained on: 60 tracks, two mixes
each. Mean F1 per track, start within 50 ms, both models at the threshold that was best on validation
(0.6 for both). The same code reproduces the author's published 0.861 and 0.838 exactly.

| | Pitch, old | Pitch, new | String and fret, old | New |
|---|---|---|---|---|
| Demucs | 0.828 | 0.850 (+2.0 to +3.4%) | 0.768 | 0.802 (+3.2 to +5.8%) |
| BS-RoFormer SW | 0.917 | 0.917 (-0.3 to +0.4%) | 0.874 | 0.879 (-0.2 to +1.5%) |
| Both, the main figure | 0.872 | 0.884 (**+1.3%**, +0.9 to +1.7%) | 0.821 | 0.841 (+1.7 to +3.2%) |
| Clean guitar | 0.928 | 0.928 (-0.4 to +0.4%) | 0.900 | 0.902 (-0.5 to +1.0%) |

- **The aim was out of reach from the start.** On clean guitar the old model scores 0.928. Not being disturbed
  by the band at all would therefore give 6%, not 10%.
- The gain is real but small, and only with Demucs. It is largest where the guitar is quiet (-10 to -7 dB: 0.748
  to 0.785) and where winds, strings or keys play (0.814 to 0.846, against 0.854 to 0.858 without them).
- Choosing a cleaner separator matters far more: BS-RoFormer SW instead of Demucs is worth 9 points.
- So does the threshold. The old model at 0.6 instead of its stored 0.45 gains 1.6 points here (0.856 to
  0.872), more than a night of training. On real songs it also loses notes, see below.
- Averaging the weights (75% new, 25% original) was better on validation than either alone.

**On real songs there is no convincing gain.** Referee: what MuScriptor hears in the BS-RoFormer SW guitar,
a guess and not the truth. Found / confirmed, for the notes of Guitab alone:

| | Old, 0.45 as in the app | Old, 0.6 | Fine-tuned, 0.6 |
|---|---|---|---|
| Song 1, Demucs | 76% / 46% | 67% / 57% | 68% / 56% |
| Song 1, BS-RoFormer SW | 84% / 89% | 73% / 93% | 79% / 87% |
| Song 2, BS-RoFormer SW | 67% / 73% | 62% / 79% | 63% / 80% |

Most of the difference with the app comes from the threshold, not from the training. Listening files:
"Guitab test - old" and "- fine-tuned", first 90 s of song 1. **Nobody has judged them yet.**

Limits: the bands are not playing with the guitar, although key and tempo were matched for about 70% of the
mixes. GuitarSet is one acoustic guitar. Demucs learned from MUSDB18's training songs, so its separation of
training and validation bands is probably better than on an unknown song.

## Recognising GuitarSet (2026-12-25)
`tab/originals.py`, on copies as 96 kbit/s MP3, a third of them without their first 0.4 or 1.3 seconds.

| | Result |
|---|---|
| Clips recognised | 360 of 360, no wrong ones |
| Lowest likeness of a right match | 0.942 |
| Highest likeness of a wrong clip, in an earlier test at 64 kbit/s | 0.590 |
| Error of the measured time shift | at most 5 ms |
| Pieces of 30 s from the owner's songs taken for a clip | 0 of 35 |
| Time | 0.1 to 0.2 s, only for recordings under 51 s |

As a tab, 62,401 of the 62,476 labelled notes are written; the rest are ornaments on a string that is
already in use at that place. Notes stand 21 ms (median) from where they were played, 82 ms for 99%. The
0.4% that stand further than 100 ms away are fast ornaments in crowded beats. (After decision 40.)

One clip (`02_Rock1-90-C#_comp`) also got a generated quick tab, as a first look and not as a benchmark:
173 of 227 notes found, 159 of them on the right string, and 19 notes that were not played.

## Strums as one chord (2026-12-25)
Bars 2 to 9 of the tab that a fingerstyle video shows (song 4, capo 3), copied by eye, against ours.
The rules were adjusted on these same bars, so expect somewhat less on other songs.

| | Before | After | Tab in the video |
|---|---|---|---|
| Columns | 86 | 66 | 62 |
| Its notes that we write | 103 | 109 | 113 |
| Notes that it does not have | 52 | 21 | 0 |
| Strummed chords complete in one column | 4 | 9 | 11 |
| Thirty-second notes in the whole song | 87 | 19 | |

On 35 clips of GuitarSet the note F1 went from 0.805 to 0.800: a few notes that only one model hears move to
the time of the other. Those chords are strummed fast and hardly fell apart before (3 of 1,909 string pairs).
Of song 3, which has almost no guitar, more notes became thirty-seconds (102 to 122).

What remains of them in song 4 stands mostly in bars where the beat tracker loses the beat.
