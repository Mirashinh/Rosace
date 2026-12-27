# Third-party notices

Rosace's own code is under the [MIT licence](LICENSE). This file lists what comes from others. The MIT licence of
Rosace does **not** cover the model weights: each has its own licence, and several forbid commercial use.

## Model weights

None of them is in this repository. Rosace downloads them from their authors when they are first needed, and checks
the SHA-256. Details: [model registry](docs/model_registry.md).

| Model | Used for | Licence of the weights | Commercial use |
|---|---|---|---|
| Beat This! | Beats and bars | MIT | Yes |
| ChordMini BTC-CL | Chords | MIT repository; the checkpoint is not named | Ask the authors |
| Klangio strumming | Strokes | Apache 2.0 | Yes |
| Demucs `htdemucs_6s` | Separate instruments | Not stated; the author believes CC BY-NC | **No** |
| Guitab E25 | Tab | CC BY-NC-SA 4.0 | **No** |
| MuScriptor Medium | Second opinion on notes | CC BY-NC 4.0; each user accepts it and downloads the file | **No** |
| BS-RoFormer SW | Cleaner guitar | Unknown, so Rosace offers no download | **No** |

## Code copied into this repository

Each folder has the original licence, the commit it comes from and what was changed.

| Folder | From | Licence |
|---|---|---|
| `backend/src/rosace/models/chordmini/vendor` | [ChordMini](https://github.com/ptnghia-j/ChordMini), (c) 2026 ChordMini contributors | MIT |
| `backend/src/rosace/models/guitab/vendor` | [guitab](https://github.com/DanieleMorotti/guitab), (c) 2026 Daniele Morotti | MIT |
| `backend/src/rosace/models/roformer/vendor` | [Music-Source-Separation-Training](https://github.com/ZFTurbo/Music-Source-Separation-Training), (c) 2024 Roman Solovyev | MIT |
| `backend/src/rosace/models/klangio/vendor` | [guitar-strumming-transcription](https://github.com/Klangio/guitar-strumming-transcription), (c) 2024-2025 Klangio GmbH | Apache 2.0 |

## Data in this repository

`backend/src/rosace/guitarset/clips.npz` is made from the annotations of **GuitarSet 1.1.0** by Q. Xi, R. Bittner,
J. Pauwels, X. Ye and J. P. Bello ([Zenodo](https://zenodo.org/records/3371780)),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It holds no audio.
[What was changed](backend/src/rosace/guitarset/README.md).

## Libraries in the built interface

`frontend/dist`, which is also in the package for friends, contains these libraries.

| Library | Copyright | Licence |
|---|---|---|
| React, React DOM, Scheduler | Meta Platforms, Inc. and affiliates | MIT |
| Zustand | 2019 Paul Henschel | MIT |
| Signalsmith Stretch | Geraint Luff, Signalsmith Audio | MIT |
| TinySoundFont, in alphaTab | 2017, 2018 Bernhard Schelling | MIT |
| SFZero, in alphaTab | 2012 Steve Folta | MIT |
| Lucide | 2026 Lucide Icons and Contributors | ISC |
| alphaTab 1.9.0, unmodified | Daniel Kuschny and Contributors | [MPL 2.0](https://mozilla.org/MPL/2.0/); [source](https://github.com/CoderLine/alphaTab) |
| Bravura, the music font in alphaTab | 2015 Steinberg Media Technologies GmbH | SIL OFL 1.1 |

alphaTab asks that its name under a drawn score [stays visible](https://alphatab.net/docs/attribution). Rosace does
not hide it.

## Libraries that the installation downloads

Python packages are named in `backend/uv.lock`, tools for building in `frontend/package-lock.json`. They are installed
from PyPI and npm and are not part of this repository. Nearly all are under MIT, BSD, Apache 2.0 or ISC. The
exceptions: `soxr` and `lameenc` (LGPL), `certifi` and `tqdm` (MPL 2.0), and `yt-dlp` (Unlicense). FFmpeg is installed by
the user and started as a separate program; Homebrew's build is under the GPL.

## Licence texts

### MIT

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

### ISC (Lucide)

```
ISC License

Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### SIL Open Font License 1.1 (Bravura)

```
Copyright © 2015, Steinberg Media Technologies GmbH (http://www.steinberg.net/),
with Reserved Font Name "Bravura".

This Font Software is licensed under the SIL Open Font License, Version 1.1.
This license is copied below, and is also available with a FAQ at:
http://scripts.sil.org/OFL


-----------------------------------------------------------
SIL OPEN FONT LICENSE Version 1.1 - 26 February 2007
-----------------------------------------------------------

PREAMBLE
The goals of the Open Font License (OFL) are to stimulate worldwide
development of collaborative font projects, to support the font creation
efforts of academic and linguistic communities, and to provide a free and
open framework in which fonts may be shared and improved in partnership
with others.

The OFL allows the licensed fonts to be used, studied, modified and
redistributed freely as long as they are not sold by themselves. The
fonts, including any derivative works, can be bundled, embedded, 
redistributed and/or sold with any software provided that any reserved
names are not used by derivative works. The fonts and derivatives,
however, cannot be released under any other type of license. The
requirement for fonts to remain under this license does not apply
to any document created using the fonts or their derivatives.

DEFINITIONS
"Font Software" refers to the set of files released by the Copyright
Holder(s) under this license and clearly marked as such. This may
include source files, build scripts and documentation.

"Reserved Font Name" refers to any names specified as such after the
copyright statement(s).

"Original Version" refers to the collection of Font Software components as
distributed by the Copyright Holder(s).

"Modified Version" refers to any derivative made by adding to, deleting,
or substituting -- in part or in whole -- any of the components of the
Original Version, by changing formats or by porting the Font Software to a
new environment.

"Author" refers to any designer, engineer, programmer, technical
writer or other person who contributed to the Font Software.

PERMISSION & CONDITIONS
Permission is hereby granted, free of charge, to any person obtaining
a copy of the Font Software, to use, study, copy, merge, embed, modify,
redistribute, and sell modified and unmodified copies of the Font
Software, subject to the following conditions:

1) Neither the Font Software nor any of its individual components,
in Original or Modified Versions, may be sold by itself.

2) Original or Modified Versions of the Font Software may be bundled,
redistributed and/or sold with any software, provided that each copy
contains the above copyright notice and this license. These can be
included either as stand-alone text files, human-readable headers or
in the appropriate machine-readable metadata fields within text or
binary files as long as those fields can be easily viewed by the user.

3) No Modified Version of the Font Software may use the Reserved Font
Name(s) unless explicit written permission is granted by the corresponding
Copyright Holder. This restriction only applies to the primary font name as
presented to the users.

4) The name(s) of the Copyright Holder(s) or the Author(s) of the Font
Software shall not be used to promote, endorse or advertise any
Modified Version, except to acknowledge the contribution(s) of the
Copyright Holder(s) and the Author(s) or with their explicit written
permission.

5) The Font Software, modified or unmodified, in part or in whole,
must be distributed entirely under this license, and must not be
distributed under any other license. The requirement for fonts to
remain under this license does not apply to any document created
using the Font Software.

TERMINATION
This license becomes null and void if any of the above conditions are
not met.

DISCLAIMER
THE FONT SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO ANY WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT
OF COPYRIGHT, PATENT, TRADEMARK, OR OTHER RIGHT. IN NO EVENT SHALL THE
COPYRIGHT HOLDER BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
INCLUDING ANY GENERAL, SPECIAL, INDIRECT, INCIDENTAL, OR CONSEQUENTIAL
DAMAGES, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING
FROM, OUT OF THE USE OR INABILITY TO USE THE FONT SOFTWARE OR FROM
OTHER DEALINGS IN THE FONT SOFTWARE.
```
