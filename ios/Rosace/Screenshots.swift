#if targetEnvironment(macCatalyst)
  import RosaceKit
  import SwiftUI

  /// Draws the screens of the app to files, on a Mac and without a simulator. It is not part of the
  /// iPhone app. `ios/screenshots.sh` starts it with a test Rosace full of invented songs.
  struct Screenshots: View {
    var body: some View {
      RosaceMark(size: 120, isWaiting: true).padding(60)
        .task {
          do { try await Photographer().run() } catch { print("Pictures failed: \(error)") }
          exit(0)
        }
    }
  }

  private final class MemoryVault: TokenVault, @unchecked Sendable {
    private var token: String?
    func read() -> String? { token }
    func save(_ token: String) { self.token = token }
    func remove() { token = nil }
  }

  private struct Phone {
    var name: String
    var size: CGSize
    var insets: UIEdgeInsets

    static let all = [
      Phone(
        name: "large", size: .init(width: 402, height: 874),
        insets: .init(top: 59, left: 0, bottom: 34, right: 0)),
      Phone(
        name: "small", size: .init(width: 375, height: 667),
        insets: .init(top: 20, left: 0, bottom: 0, right: 0)),
    ]
  }

  private final class Photographer {
    private let environment = ProcessInfo.processInfo.environment
    private var scene: UIWindowScene {
      UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first!
    }

    func run() async throws {
      guard let link = environment["ROSACE_LINK"].flatMap(PairingLink.init) else { return }
      let settings = UserDefaults(suiteName: "rosace-pictures-\(UUID().uuidString)")!
      let folder = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
      let library = Library(
        store: SongStore(root: folder), vault: MemoryVault(), settings: settings)
      try await photograph("connect") { ConnectView(library: library) }
      try await library.connect(link, deviceName: "Pictures", patience: .zero)
      print("Connected to a Mac with \(library.songs.count) songs")

      func open(_ title: String) async -> SongSession {
        let song = library.songs.first { $0.title.hasPrefix(title) }!
        let session = SongSession(song: song, library: library, settings: settings)
        await session.open()
        print(title, session.stage, "sound:", session.canPlay, session.soundProblem ?? "")
        return session
      }
      let flats = await open("The Slow")
      let sharps = await open("Gravel")
      let nine = await open("Nine")
      let sketch = await open("Unfinished")

      try await photograph("songs") { SongsView(library: library) }
      nine.loopBars(4, 7)
      nine.seek(nine.measures[5].start + 0.4)
      nine.setRate(0.75)
      nine.hear(.noGuitar)
      while nine.wantedMix != nil { try await Task.sleep(for: .seconds(0.1)) }
      try await photograph("song-loop") { Framed(session: nine) }
      sharps.seek(sharps.measures[7].start + 0.3)
      try await photograph("song") { Framed(session: sharps) }
      flats.setCapo(1)
      flats.seek(flats.measures[9].start + 0.3)
      try await photograph("song-capo") { Framed(session: flats) }
      try await photograph("song-large-text", phones: [Phone.all[0]], styles: [.light]) {
        Framed(session: flats).dynamicTypeSize(.accessibility2)
      }
      try await photograph("no-chords", styles: [.light]) { Framed(session: sketch) }

      // The same songs when the Mac is away.
      settings.set(try JSONEncoder().encode(MacAddress(host: "10.255.255.1")!), forKey: "mac")
      let vault = MemoryVault()
      vault.save("none")
      let away = Library(store: library.store, vault: vault, settings: settings)
      library.removeFromPhone(sketch.song.id)
      await away.refresh()
      try await photograph("songs-away") { SongsView(library: away) }
    }

    private func photograph(
      _ name: String, phones: [Phone] = Phone.all,
      styles: [UIUserInterfaceStyle] = [.light, .dark],
      @ViewBuilder _ content: () -> some View
    ) async throws {
      for phone in phones {
        for style in styles {
          let host = UIHostingController(rootView: content().tint(.rose))
          let window = UIWindow(windowScene: scene)
          window.frame = CGRect(origin: .zero, size: phone.size)
          window.overrideUserInterfaceStyle = style
          window.rootViewController = host
          window.isHidden = false
          // Room for the clock and the home indicator, minus what a window on a Mac has anyway.
          window.layoutIfNeeded()
          let given = host.view.safeAreaInsets
          host.additionalSafeAreaInsets = UIEdgeInsets(
            top: max(phone.insets.top - given.top, 0), left: 0,
            bottom: max(phone.insets.bottom - given.bottom, 0), right: 0)
          try await Task.sleep(for: .seconds(0.9))
          let format = UIGraphicsImageRendererFormat()
          format.scale = 2
          let picture = UIGraphicsImageRenderer(size: phone.size, format: format).image { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
          }
          window.isHidden = true
          let file = "\(name)-\(phone.name)-\(style == .dark ? "dark" : "light").png"
          let target = URL(filePath: environment["ROSACE_PICTURES"] ?? ".").appending(path: file)
          try picture.pngData()!.write(to: target)
        }
      }
    }
  }

  /// A song as it is seen in the app, below its title.
  private struct Framed: View {
    var session: SongSession
    var body: some View {
      NavigationStack {
        SongView(session: session)
          .background(Color.canvas)
          .songTitle(session.song)
      }
    }
  }
#endif
