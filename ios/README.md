# Rosace on your iPhone

The chords of your songs on the music stand: what to play now, what comes next, slower, in a loop, and without
the guitar. The iPhone gets everything from Rosace on your Mac, over your own Wi-Fi, and keeps the songs you
open, so they also work without the Mac. It finds no chords itself, and has no tab.

You need an iPhone with iOS 18 or later, a cable, this Mac with Xcode, and an Apple ID. A free one is enough.

## Put the app on your iPhone

1. **Open the project.** Double-click `Rosace.xcodeproj` in this folder. If Xcode asks to install something for
   iOS, agree: it needs that to talk to your iPhone. It can be several GB.
2. **Sign in.** In the menu bar: Xcode, Settings, then Accounts. Press **+**, choose Apple ID, and sign in.
3. **Choose your team.** Click the blue **Rosace** at the top of the list on the left, then **Rosace** under
   Targets, then the tab **Signing & Capabilities**. At **Team**, choose your name (Personal Team).
4. **If a red message says the identifier is not available**, somebody already uses it. Change **Bundle
   Identifier** from `app.rosace.ios` to something of your own, such as `app.rosace.ios.yourname`.
5. **Connect the iPhone** with the cable, unlock it, and tap **Trust** when it asks.
6. **Turn on Developer Mode** on the iPhone: Settings, Privacy & Security, Developer Mode, at the very bottom.
   The iPhone restarts and asks once more. The switch only appears after the iPhone was connected to Xcode.
7. **Start it.** At the top of the Xcode window, choose your iPhone instead of "Any iOS Device", and press the
   triangle (▶). The first time takes a few minutes.
8. **Trust yourself.** The first time, the iPhone refuses to open the app. On the iPhone: Settings, General,
   VPN & Device Management, tap your Apple ID, then **Trust**. Press ▶ again, or tap the app.

**After 7 days the app stops opening.** That is Apple's rule for free accounts. Connect the iPhone and press ▶
again: your songs and the connection to the Mac stay. With a paid developer account it lasts a year.

## Connect it to Rosace

1. On the Mac, open Rosace, then **Settings**, then **iPhone**, and turn it on.
2. On the iPhone, open **Rosace** (not the Camera app, which cannot read this code), press **Scan the code**, and point it at the screen of the Mac.
3. The iPhone asks whether Rosace may find devices on your local network. **Allow** it: without that it cannot
   reach your Mac. You can change it later in Settings, Privacy & Security, Local Network.

This is needed once for each iPhone. iPhone access turns itself off when Rosace on the Mac restarts, so turn it on
again when you want new songs.

If the Mac cannot be reached: both must be on the same Wi-Fi, not on a guest network, and Rosace must be open. If
the Mac's firewall asks about incoming connections for Python, allow them.

## Is this safe?

What is sent between iPhone and Mac is **not encrypted**. Somebody on the same Wi-Fi who knows how could listen in
or copy the key of your iPhone, so use it at home and not in a café. The iPhone can only read songs, chords and
sound. It cannot change or delete anything. You can remove an iPhone in the Mac's Settings at any time.

## For developers

| Path | Contents |
|---|---|
| `RosaceKit/` | Everything that is not a view: connection, storage, chords, player. No dependencies |
| `Rosace/` | The app: SwiftUI views |
| `make-icon.swift` | Draws the icon from `frontend/public/icon.svg` |
| `end-to-end.sh` | Pairs RosaceKit with a running test Rosace, over the network |
| `screenshots.sh` | Draws the screens to `screenshots/` without a simulator, through Mac Catalyst |

If `xcode-select` points to the command line tools, put
`DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer` in front of these commands.

```bash
cd ios/RosaceKit && swift test                  # ROSACE_SOUND=1 also uses the sound output, silently
cd ios && xcodebuild -project Rosace.xcodeproj -scheme Rosace -sdk iphoneos \
  -destination 'generic/platform=iOS' -derivedDataPath build CODE_SIGNING_ALLOWED=NO build
```

Your Apple team can stay out of Git: put `DEVELOPMENT_TEAM = ...` in `ios/Local.xcconfig`.

The chord rules exist twice, in TypeScript and in Swift. `frontend/src/music/iphone.test.ts` writes down the
answers of the first, and `swift test` compares the second with them.
