import RosaceKit
import SwiftUI

/// Opens a song, and keeps its sound going until the screen is left.
struct SongScreen: View {
  var song: Song
  var library: Library
  @State private var session: SongSession?
  @State private var sound: SystemSound?

  var body: some View {
    ZStack {
      Color.canvas.ignoresSafeArea()
      if let session { SongView(session: session) }
    }
    .task {
      if session == nil {
        let session = SongSession(song: song, library: library)
        sound = SystemSound(session: session, artwork: ImageRenderer(content: Artwork()).uiImage)
        self.session = session
      }
      await session?.open()
    }
    .onDisappear {
      session?.close()
      sound?.close()
      (session, sound) = (nil, nil)
      UIApplication.shared.isIdleTimerDisabled = false
    }
    .songTitle(song)
  }
}

extension View {
  func songTitle(_ song: Song) -> some View {
    navigationBarTitleDisplayMode(.inline)
      .toolbar {
        ToolbarItem(placement: .principal) {
          VStack(spacing: 0) {
            Text(song.title).font(.headline)
            if let artist = song.artist {
              Text(artist).font(.caption).foregroundStyle(Color.muted)
            }
          }
          .lineLimit(1)
          .accessibilityElement(children: .combine)
          .accessibilityAddTraits(.isHeader)
        }
      }
  }
}

/// The picture on the lock screen.
private struct Artwork: View {
  var body: some View {
    RosaceMark(size: 420).frame(width: 600, height: 600).background(Color.canvas)
  }
}

struct SongView: View {
  var session: SongSession
  @State private var clock = FrameClock()

  var body: some View {
    Group {
      switch session.stage {
      case .loading:
        RosaceMark(size: 110, isWaiting: true).accessibilityHidden(false)
          .accessibilityLabel("Loading")
      case .ready: chords
      case .withoutChords:
        Message(
          title: "No chords yet",
          text: "Rosace finds them on your Mac. Open this song there once, then look again.",
          action: "Look again"
        ) { await session.open() }
      case .failed(let problem):
        Message(title: "This song is not here yet", text: problem, action: "Try again") {
          await session.open()
        }
      }
    }
    .frame(maxWidth: .infinity, maxHeight: .infinity)
    .onAppear { clock.run(session.isPlaying ? session : nil) }
    .onDisappear { clock.run(nil) }
    .onChange(of: session.isPlaying) { _, isPlaying in
      clock.run(isPlaying ? session : nil)
      UIApplication.shared.isIdleTimerDisabled = isPlaying
    }
  }

  private var chords: some View {
    GeometryReader { box in
      VStack(spacing: 10) {
        NowNext(session: session, isTall: box.size.height > 660)
        Choices(session: session)
        BarGrid(session: session)
        Dock(session: session)
      }
      .padding(.horizontal, 16)
      .padding(.top, 4)
      .padding(.bottom, box.safeAreaInsets.bottom > 0 ? 0 : 10)
    }
  }
}

/// Which chords, which capo, and who is heard.
private struct Choices: View {
  @Bindable var session: SongSession

  var body: some View {
    HStack(spacing: 8) {
      Picker("Chords", selection: $session.level) {
        Text("Simple").tag(ChordLevel.simple)
        Text("Beginner").tag(ChordLevel.beginner)
      }
      .pickerStyle(.segmented)
      .frame(maxWidth: 190)
      Spacer(minLength: 0)
      Menu {
        Picker(
          "Capo",
          selection: Binding {
            session.capo
          } set: {
            session.setCapo($0)
          }
        ) {
          ForEach(0...highestCapo, id: \.self) { Text($0 == 0 ? "No capo" : "Capo \($0)").tag($0) }
        }
      } label: {
        Pill(text: session.capo == 0 ? "Capo" : "Capo \(session.capo)", isOn: session.capo > 0)
      }
      .accessibilityLabel(session.capo == 0 ? "No capo" : "Capo \(session.capo)")
      if session.stems != nil, session.canPlay { listening }
    }
    .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
  }

  private var listening: some View {
    Menu {
      Picker(
        "Listen to",
        selection: Binding {
          session.wantedMix ?? session.mix
        } set: {
          session.hear($0)
        }
      ) {
        ForEach(Mix.allCases, id: \.self) { Text($0.title).tag($0) }
      }
    } label: {
      if session.wantedMix != nil {
        let part = session.library.downloads[session.song.id] ?? 1
        Pill(text: part.formatted(.percent.precision(.fractionLength(0))), isOn: true)
      } else {
        Pill(text: session.mix.title, isOn: session.mix != .everyone)
      }
    }
    .accessibilityLabel("Listen to: \(session.mix.title)")
  }
}

extension Mix {
  /// The words of the Mac.
  var title: String {
    switch self {
    case .everyone: "Everyone"
    case .guitar: "Guitar"
    case .noGuitar: "No guitar"
    }
  }
}

private struct Pill: View {
  var text: String
  var isOn: Bool

  var body: some View {
    Text(text)
      .font(.footnote.weight(.semibold).monospacedDigit())
      .fixedSize()
      .foregroundStyle(isOn ? Color.rose : Color.ink)
      .padding(.horizontal, 11)
      .frame(minHeight: 32)
      .background(isOn ? Color.roseSoft : Color.raised, in: .capsule)
  }
}

/// Something is missing, and what to do about it.
struct Message: View {
  var title: String
  var text: String
  var action: String
  var act: () async -> Void

  var body: some View {
    VStack(spacing: 12) {
      RosaceMark(size: 96, progress: 0).padding(.bottom, 8)
      Text(title).font(.system(.title2, design: .serif))
      Text(text).foregroundStyle(Color.muted)
      Button(action) { Task { await act() } }
        .buttonStyle(PrimaryButton())
        .frame(maxWidth: 220)
        .padding(.top, 10)
    }
    .multilineTextAlignment(.center)
    .foregroundStyle(Color.ink)
    .padding(32)
  }
}

/// Moves the screen once for every frame while music plays. It reads the time and never keeps it.
private final class FrameClock: NSObject {
  private var link: CADisplayLink?
  private weak var session: SongSession?

  func run(_ session: SongSession?) {
    self.session = session
    link?.invalidate()
    link = nil
    guard session != nil else { return }
    link = CADisplayLink(target: self, selector: #selector(frame))
    link?.preferredFrameRateRange = CAFrameRateRange(minimum: 30, maximum: 60, preferred: 60)
    link?.add(to: .main, forMode: .common)
  }

  @objc private func frame() { session?.follow() }
}
