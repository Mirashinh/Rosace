# Privacy

**Rosace collects nothing.** There is no account, no server of ours, no analytics and no crash report. The author of
Rosace receives no data about you or your music.

This is a plain description of what the software does. It is not legal advice.

## What stays on your Mac

| What | Where |
|---|---|
| Your recordings, and what is made from them | `data/library`, `data/analysis` |
| Titles, corrections, settings of songs, connected iPhones | `data/rosace.db` |
| Models | `weights/` |
| Choices in the interface | Your browser, for `127.0.0.1` |
| The optional ChatGPT sign-in | The macOS Keychain |

New source installations keep their library in `~/Library/Application Support/Rosace/data`.
An existing checkout library is reused by its macOS owner. The package also stores its models in
`~/Library/Application Support/Rosace`.

Deleting a song in the app also deletes its files and results. To remove everything: sign out of ChatGPT in Settings,
then delete the folder of Rosace. On an iPhone, deleting the app deletes its songs. Also remove that iPhone in the
Mac's Settings, so that its key stops working.

## When Rosace uses the internet

Whoever receives a request sees your IP address, as with any website. Recordings are never sent.

| When | To | What is sent |
|---|---|---|
| Installing | PyPI, npm, Homebrew | Names of packages |
| A model is needed for the first time | JKU Linz, GitHub or Hugging Face | A request for the file |
| You paste a YouTube link and agree | YouTube (Google) | The address of that video |
| You sign in and press **Review** for a song | OpenAI | See below |

`ROSACE_OFFLINE=1` stops model downloads, YouTube and the review.

## The optional AI review

Off until you sign in with your own ChatGPT account and press **Send and review** for one song.

- **Sent:** the draft notes with their times, bars, chords, tuning and capo; a picture of the isolated guitar's sound;
  and still frames if the song has a video, unless you switch them off. A video can show people: only send one if
  they agree.
- **Not sent:** audio, title, artist and files.

OpenAI handles this under its own [privacy policy](https://openai.com/policies/privacy-policy/) and the settings of
your account. Rosace sees the email address of that account, to show which one is used, and keeps it in the Keychain.

## The iPhone app

It talks only to the Mac you connect it to, never to the internet. It keeps the songs you open and the key of your Mac
on the phone. The camera is only used to read the code on the Mac's screen; nothing is recorded.

What goes between Mac and iPhone is **not encrypted**. Use it on a network you trust. See [SECURITY.md](SECURITY.md).

## Recordings of other people

Rosace is a tool for practising at home. You are responsible for having the right to use what you add. YouTube's terms
do not allow downloading unless YouTube or the owner permits it, which the app says before the first link.
