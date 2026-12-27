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

### 8. Chord levels are views
Raw scores are stored and never modified; levels are computed on request. The interface offers
Standard, Simple and Beginner. (Raw and Light were removed from it at the owner's request.)

- **Standard** merges chords under half a second into the longer neighbour. Upstream deletes
  them and leaves holes.
- **Simple** averages scores inside each beat, then finds the most likely sequence in which every
  chord lasts at least 2 beats and about 1 s (4 beats in fast songs), by dynamic programming.
  In doubt, a change goes to the 1 of a bar rather than to the beat after it. Beginner does too.
- **Beginner** does the same with about 2 s, after adding up the probabilities of each root's
  major-like and minor-like chords. Diminished chords become minor, which is an approximation.

The minimum durations and the cost of a change are choices, not calibrated values.

### 9. Tempo averages the intervals near the median
Beat This! reports on a 20 ms grid, so the median alone reads 96 BPM as 97.

### 10. SQLite plus files, no ORM
Four tables and short queries. Audio and arrays stay on disk where they can be inspected.

### 11. Weights are pinned by SHA-256 and loaded with `weights_only=True`
A PyTorch checkpoint can contain code. This mode refuses anything but tensors.

### 12. ffmpeg may only open four audio formats
Playlist files can make ffmpeg read other files or URLs. A format allow-list prevents it.

### 13. The beat model is a per-song choice
Beat This! large had fewer irregular bars on one real song and more on another, so small stays the
default. There is no separate setting: a song's model is the one behind the result it shows. A
failed switch therefore changes nothing, running again keeps the model, and switching back reuses
the stored run. The first model of each kind in `registry.py` is the default.

### 14. Metronome clicks are planned on the audio clock
Timers in a web page can be tens of milliseconds late. `PlaybackClock.crossings` works out when
playback passes each beat, and `ClickTrack` hands those clicks to the audio thread up to 1.5 s
ahead. Any seek, pause, loop or speed change withdraws the later ones and plans again. The clicks
follow the detected beats, so they also follow their mistakes.

### 15. Steady beats are a view too
Models report some beats twice, under 0.2 s apart, and mark some bar lines wrongly. `steady.py`
removes doubles, keeps counting through silences of up to 12 beats when the pulse is steady on both sides, and finds the most plausible bars
for the whole song by dynamic programming over the model's own downbeat scores. A new meter needs
support from several bars. "As detected" shows the untouched prediction.

The costs are choices, not calibrated values. A 2/4 section inside a 4/4 song is read as 4/4,
because the two cannot be told apart from beats alone.

### 16. The metronome follows a tempo map, not each beat
Beat This! has no notion of tempo: it marks frames 20 ms apart, so clicking on each beat wobbles.
`tempo_map.py` fits an even pulse per section, or a gradual one, by dynamic programming with
sections of at least 16 beats that start on a bar. The price is that the click may drift from a
player who plays freely, so "As played" keeps the click on every detected beat. Beats per bar are
counted, but the note value (2/4 or 2/8) is a matter of notation and cannot be heard.

### 17. Rests are measured, not predicted
Neither model reports silence: Beat This! finds beats and ChordMini keeps naming the last chord.
`rests.ts` compares the loudness of each beat, from the waveform peaks, with the beats around it and
shows a quarter rest from 14 dB below, once per silence and bar. That limit is a choice. It hears the whole mix, so a guitar
resting while others play needs the separated stems of Milestone 3.

### 18. A video follows the audio, never the reverse
A `<video>` element cannot share the audio engine's clock, so the two would drift. The picture is
muted and corrected on every frame, by at most 15% of its speed, or with a jump beyond 0.25 s.
Ears notice a stretched or skipped sound; eyes do not notice a slightly faster picture.

Sound in a video may start after the picture. The FLAC keeps that silence, so one second number
means the same moment in both. H.264 is copied untouched; anything else is converted once.

### 19. YouTube videos are downloaded with yt-dlp
Requested by the project owner. The official embedded player gives no access to the sound, so
chords could not be analyzed, and it needs a connection every time. The price: downloading is
generally against YouTube's terms, and it breaks when YouTube changes. The interface says to import
only videos you have the right to use. Nothing is downloaded unless a link is submitted.

Only the 11-character video id is taken from the link, and the address is rebuilt from it, so
playlists, other websites and local files are never opened. `ROSACE_OFFLINE=1` refuses links.

### 20. The original Demucs, not an MLX port
A 204 s song takes 11 s with PyTorch on MPS and 6 s with `demucs-mlx` 1.6.1, start-up included.
PyTorch is already installed for the other models, comes from the author, and matched its own CPU
output within 100 dB; the MLX port differed more (28 to 62 dB). Five seconds, once per song, do
not justify a second framework. `mlx-demucs`, named in the specification, is much less maintained.

Random shifts are off, so the same recording always gives the same stems.

### 21. A full mix is exactly the recording
Separated stems do not add up to the original. The five named stems are subtracted from the
recording, and what remains is played as "Other". With every fader up you hear the recording, so
the original never has to play next to its stems. The model's own "other" stays on disk, untouched.

### 22. An instrument that is hardly there is shown as such
Demucs always returns six stems. One that is 25 dB below the recording is mostly leakage, so the
mixer dims it, and rests are not read from such a guitar. The limit is a choice, set after seeing
three songs: present instruments were at most 21 dB below, absent ones at least 32 dB.

### 23. Two models write one tab
Measured on a known guitar ([benchmarks](benchmarks.md)): together they find more of the notes than
either alone. A note both hear is almost always right, so the others are drawn paler.

From a cleanly isolated guitar, notes of one model are added too: leaving them out had removed a
whole chord. From a Demucs guitar only notes that both hear are kept. There, on a song with trumpets
and strings, adding the others gave 39% notes that fitted, against 45% for Guitab alone and 62% now.
"Guitab only" shows what Guitab hears by itself, for comparison.

### 24. BS-RoFormer SW is offered, not the default
It gives a much cleaner guitar and clearly better tabs. But its licence is unknown, the original
author's page is gone, and it takes about a third of the song's length. The interface says so. Its
network is included in reduced form and gives bit-for-bit the same output as the original code. Half
precision makes it twice as fast, with a difference of about -60 dB.

### 25. Rhythm: places per beat, chosen by fit
Each beat is divided in 4, 3, 8 or 6, whichever explains its notes best, and finer divisions cost
more. Triplets are only used if at least a tenth of the beats want them; otherwise they are wobbles
in the timing. Only a silence of a whole beat becomes a rest. Places closer than 90 ms are not used, because they split a strum into separate notes. The
grid comes from the detected beats, so it follows the player and also inherits beat mistakes.

### 26. Positions come from a model of a hand
Guitab knows pitches better than strings: within one picked A7 it played the same A on two strings.
So its probabilities count, but a beam search over the whole song also asks what a hand would do. It
covers four frets, moves as little as possible, plays a pitch where it just played it, and does not
leap along one string while picking a chord. What no hand can play is left out and counted.

An earlier version moved too many notes, and the next one trusted Guitab's strings blindly. Both
were judged worse by the owner. The weights are choices, set by looking at one song.

### 27. Drop D is recognised, other tunings are not
*Other tunings and a capo can be chosen since decision 32.* Guitab only knows standard tuning. If MuScriptor hears enough notes just below the low E, the sixth
string is taken as D and its frets are shifted. Found on a real recording with 55 low Ds.

### 28. alphaTab draws, and exports to Guitar Pro
It reads its own text format, so none of its types reach the rest of the app. Its player is off. It
is MPL-2.0, its music font Bravura is OFL, and it loads only when a tab is shown (1.3 MB).

### 29. The written tab can be heard
The first tabs were checked with numbers and looked fine, while the owner preferred the raw notes in
a listening file. A tab that cannot be heard cannot be judged. `NoteTrack` plays exactly what is on
the page with a plucked string sound, planned on the audio clock like the metronome.

### 30. Strokes are only shown where the guitar is strummed
Klangio's model learned from strumming alone. On picked notes it reports a down stroke nearly every
time, with ordinary scores, so its own output cannot tell the two apart. The notes of the tab can: a
strum sounds most strings, a pick one or two. A down stroke counts as full with 4 notes, an up stroke
with 3. Bars count as strummed if 60% of their strokes are full, and a passage needs 6 of them.

These limits are choices, made after looking at two songs. Four strings plucked together look like a
strum to this rule, and a strum of which the tab misses most notes is not shown.

### 31. Strumming runs on request, and says that it guesses
None of the three songs here is a strumming song, so it is not part of making a tab. Tests with known
strokes ([benchmarks](benchmarks.md)) show that the direction is partly inferred from the rhythm, and
that on a Demucs guitar about one direction in four is reversed. The model's scores do not reveal
which: they are as high for the wrong ones. A dot marks a stroke whose two scores are close, and the
panel says the rest in words.

Arrows show how the hand moves, as in chord books. Guitar Pro files get its own pick stroke signs.

### 32. Tuning and capo belong to the song
They are facts about a recording, so they are stored with it and not in the browser. "Automatic" is
the default and gives exactly the tabs of before. Frets are counted from the capo; chord names stay as
they sound, and the suggested shape names what the fingers hold ("G shape").

Guitab only knows standard tuning. It is asked about the pitch on each string. On a lowered string some
pitches lie below what it knows, and it cannot have an opinion about them. Those positions count as
much as its best other one, or the open strings of a lowered guitar would never be used.

There are no chord shapes for open tunings: our table only has standard ones, and a wrong shape is worse
than none. Tunings that raise a string, and changes within a song, are not covered.

### 33. GAPS is not part of the app
The note detector of yt-guitar-tabs is the best single model measured here, but adding it did not give
fewer missing *and* fewer wrong notes on every recording ([benchmarks](benchmarks.md)). It would also
be a third network, with 23 s per song. The owner decides by ear between two listening files. If the
new one wins, the rule for a clean guitar is ready: keep every note, unless GAPS hears no trace of it.

### 34. An AI may review a tab, with the owner's own ChatGPT plan
The owner asked for it. It uses OpenAI's
[documented sign-in for locally hosted apps](https://developers.openai.com/siwc/token-sharing-open-source),
so there is no API key and no separate bill. That route accepts text and pictures but **no audio**:
the model sees the recording and never hears it. yt-guitar-tabs sends audio through a paid service, so
its review could not be copied. **Nobody has measured whether this one improves a tab.**

The reviewer sits behind a small interface (`review/reviewer.py`), so a provider that accepts audio
could be added. The picture has one row per semitone. It combines a long window, which separates
pitches, with a short one, which separates attacks; either alone could not be read.

### 35. A review proposes, the app decides
The model answers with changes to numbered notes, not with a new tab. Python then checks each one: the
note exists, the pitch of a moved note stays the same, a hand can hold the chord, and a new pitch stands
out in the sound. A second request sees the pictures again and can only drop changes. Text in a video
frame cannot do anything: there is no field for it. The check cannot tell a note from its overtones.

Accepted changes are stored as edits on one exact draft, recognised by a hash. "Combined" shows the
draft, and another tuning or other beats hide the review until the draft is the same again.

### 36. Tokens live in the Keychain, and one hint is left out
OpenAI suggests a file that only the owner can read. The Keychain is encrypted and just as easy, through
`keyring`. Any program run by the same Python could still ask for them, as with a file. OpenAI also
offers to skip the account choice when signing in again, by putting the last ID token in the address.
We do not: a token in an address ends up in the browser history. The ID token is checked and dropped.

The answer to a sign-in arrives on a random port of this Mac that is open only for that moment, and
counts only with the secret `state` of that attempt.

### 37. The fine-tuned Guitab is not part of the app
A night of training on separated guitars gave 1.3% better notes in tests and no convincing gain on the owner's
songs ([benchmarks](benchmarks.md)). The bar was 10%, so it is not offered. Even on perfectly clean guitar the
original would not reach that figure. What limits the tabs is the separator, and Guitab itself on clean guitar.
More of the same training will not help; more kinds of real guitar with true labels might.

### 38. A correction says what sounds, not where it is written
Correcting is the owner's work, so it must not vanish when the tab around it changes. A correction is
stored in seconds and pitches: at 0.51 s there is not an E but an F, on string 4. Another tuning only
changes its fret, other beats only its place in the bar, and a new separation may even agree with it.
An AI review does the opposite: it is tied to one exact draft, because nobody checked its changes.

Corrections come last, after the models and after a review, and count in every reading of the tab.
They replace a draft note only on the same string. Whatever no longer fits (outside every bar, or a
pitch this tuning cannot play) is counted as left out and stays stored. The models' result is one
click away, and a review keeps seeing the draft without corrections.

The browser sends the whole list each time. So undo is simply the previous list, and a half-saved
state cannot exist. New notes land on sixteenths, or on thirds where the beat already is a triplet.

### 39. Recordings of GuitarSet show their original tab
The owner asked for real tabs instead of generated ones where they exist. GuitarSet knows every string
and fret of its 360 clips, so its labels ship with the app (1.4 MB, CC BY 4.0). They are improvised
clips of 14 to 46 seconds and **contain no known song**, so ordinary music never matches.

The original tab is a separate thing, not another reading of the generated one: another route, another
type, no models, no corrections. It is shown first and needs no analysis. "Generated" is one click away,
which also makes a clip a fair test of the models: here the right answer is known.

A clip is recognised by an audio fingerprint, not by its file name or a hash of the file, so a converted or
trimmed copy works too. Comparing the sound with the labels alone needed no stored sound, but confused
7 of 360 clips, and a wrong "original" is worse than none. The threshold of 0.72 equal bits lies far from
both sides ([benchmarks](benchmarks.md)).

### 40. First the movement of the hand, then the rhythm
The owner saw thirty-second notes where the player simply strums. Every note used to get its own place in
the bar, so a chord whose strings sound one after the other fell apart. Now notes are first put together as
strokes, and a stroke gets one place. How long a strum may take depends on the tempo: at most half a
sixteenth between strings, or fast picking would turn into chords.

A slow roll fools both models. MuScriptor reports the whole chord at one moment, sometimes three times in a
row; Guitab hears each string at its own moment. If Guitab hears no string twice, the hand moved once. Notes
that each model hears alone, at the same pitch and within a sixteenth, are one note.

An arrow is only drawn when the strings follow each other over 40 ms or more. In a video that shows its
own tab, chords marked as strummed took 46 to 302 ms and plucked ones mostly under 15. A fast strum looks
like a plucked chord to these models, so it is written as a chord without an arrow.

Finer places than sixteenths are only used where strokes are really that close. Triplets need a fifth of
the beats: straight songs in GuitarSet stay below that. Numbers: [benchmarks](benchmarks.md).

### 41. Chords first, everything else on demand
The app had grown a control for every decision made along the way. For 1.0 it chooses: opening a song
finds its chords, the tab is made when somebody opens "Tab" and presses one button, with the best models
that are installed, and "Guitar" or "No guitar" separates the song by itself. The level Standard is gone,
because Simple is what people play; the raw scores are still stored. What remains for the curious sits
folded under "Advanced".

### 42. Rosace, and one colour
A rosace is the ornament around the sound hole of a guitar. Its petals are the logo, and they fill up while
a song is analysed. Rose is the only accent and always means "now" or "do this". The system font, light and
dark mode and rounded controls follow macOS. The waveform is drawn by the app itself on one canvas: WaveSurfer
only drew it, and needed its own idea of when it was ready.

### 43. A tab is written on a neck
After looking at TuxGuitar and tab-editor: the editor shows the neck at the selected moment. A click puts a
finger there, rings show the same pitch elsewhere, and you hear what you write. Notes move by dragging, and
bars can be copied. All of it ends in the same list of corrections as before (decision 38).

### 44. The code is sorted by what it knows
`music/` and `tab/` know music and nothing about files or models. `analysis/` knows how to run models and
where results are. `api/` only translates to HTTP. In the interface, `store/` has one file per role instead
of one of 840 lines, and components never talk to the server.

### 45. The iPhone gets its own door
Rosace refused everything but this Mac, and that stays so. Opening the main server to the network would have made
deleting, importing and the ChatGPT account reachable, with only checks in between. So a second, small application
listens on its own port and knows only a list of reading routes. It is off until the owner turns it on, uses only the
private address of Wi-Fi or cable, and closes when that address changes.

- **Pairing:** eight digits, in memory only, for five minutes, one use and five attempts; then a random token
  of 256 bits, of which the Mac keeps a hash. A new code needs a click, so nobody can keep guessing.
- **Plain HTTP.** A certificate that iOS accepts without a public domain has to be installed by hand, which nobody
  would do. *Cost:* somebody on the same network can listen and take the token. The interface says so.
- **No Bonjour:** any device can claim a name. The QR code carries the address, and the Mac's `.local` name, which
  macOS announces anyway, for when the router hands out a new address.
- The QR code is made by our own 200 lines (`ui/qr.ts`), checked with Apple's reader, instead of a new dependency.

### 46. The iPhone app is native, and only for playing
SwiftUI without packages. A web page on the phone would stop with a locked screen, could not keep songs, and iOS does
not let a page without HTTPS do much. Finding chords stays on the Mac, where the models are.

- **The sound is downloaded first**, not streamed: it then works without the Mac, and seeking and loops are exact.
- **Chord rules exist twice.** Sending finished names from the Mac would be less code, but capo, level and rests
  must work offline. A test writes 170 names, 4200 shapes and four songs from TypeScript, and Swift must agree.
- **Instruments:** six players start on one named sample. A common start *time* is not enough: opposite recordings
  then did not cancel out. With one sample they do, to the last one.
- **Position:** the player's sample time, minus the delays that the system reports. Compared with clicks in the real
  output of a Mac: within 10 ms, and within 30 ms after the speed changed while playing.
- Capo changes on the phone stay there. The phone never writes to the Mac.

### 47. Ready to be shown to others
A review before showing the repository outside a circle of friends.

- **MIT for our code**, the same as nearly everything it builds on, and the least a reader has to think about. The
  weights keep their own licences, and `THIRD_PARTY_NOTICES.md` says which ones forbid commercial use.
- **No download for a model without a licence.** Without one, nobody may pass BS-RoFormer SW on, so Rosace no longer
  points to it. A Mac that has the file still uses it. *Cost:* new users get the weaker guitar of Demucs.
- **No GPL library.** `yt-dlp[default]` brings `mutagen` for cover art, which we never used. Its useful parts are named
  one by one.
- **YouTube asks once.** Its terms forbid downloading without permission. A line of small print was not enough.
- **Websites cannot frame the app.** Requests with a foreign origin were refused, but a frame or a picture sends none.
  Now the browser's own label for cross-site requests counts too, and a Content Security Policy keeps the page to itself.
- **No names of commercial songs** in the measurements, and no Apple team in the Xcode project.
