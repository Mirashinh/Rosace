import Foundation
import Testing

@testable import RosaceKit

@Suite struct AddressTests {
  @Test func onlyHomeNetworksAreAccepted() {
    let good = ["192.168.1.20", "10.0.0.1", "172.16.0.1", "172.31.255.255", "My-Mac.local"]
    let bad = [
      "8.8.8.8", "172.32.0.1", "192.169.1.1", "127.0.0.1", "example.com", "evil.local.example.com",
      "192.168.1", "192.168.1.256", "192.168.1.1.1", ".local", "a b.local", "a/b.local",
      "192.168.1.1@evil.com", "", "٣.1.1.1",
    ]
    #expect(good.allSatisfy { MacAddress(host: $0) != nil })
    #expect(bad.filter { MacAddress(host: $0) != nil } == [])
  }

  @Test func typedAddresses() {
    #expect(MacAddress(typed: " 192.168.1.20 ")?.port == 8322)
    #expect(MacAddress(typed: "192.168.1.20:9000")?.port == 9000)
    for text in [
      "192.168.1.20:", "192.168.1.20:x", "192.168.1.20:70000", "1:2:3", "http://10.0.0.1",
    ] {
      #expect(MacAddress(typed: text) == nil, "\(text)")
    }
  }

  @Test func links() {
    let link = PairingLink(
      "rosace://pair?host=192.168.1.20&port=8322&code=01234567&name=My-Mac.local")
    #expect(link?.code == "01234567" && link?.address.name == "my-mac.local")
    #expect(
      link?.address.urls.map(\.absoluteString) == [
        "http://192.168.1.20:8322", "http://my-mac.local:8322",
      ])
    for text in [
      "https://example.com", "rosace://pair?host=8.8.8.8&port=1&code=01234567",
      "rosace://pair?host=10.0.0.1&port=8322", "rosace://pair?host=10.0.0.1&port=8322&code=123",
    ] {
      #expect(PairingLink(text) == nil, "\(text)")
    }
    // A strange name is left out, and the address still works.
    let odd = PairingLink("rosace://pair?host=10.0.0.1&port=1&code=01234567&name=evil.example")
    #expect(odd != nil && odd?.address.name == nil)
    #expect(PairingLink.digits("0123 4567") == "01234567")
    #expect(PairingLink.digits("0123 456x") == nil)
  }
}

final class MemoryVault: TokenVault, @unchecked Sendable {
  private let lock = NSLock()
  private var token: String?
  init(_ token: String? = nil) { self.token = token }
  func read() -> String? { lock.withLock { token } }
  func save(_ token: String) { lock.withLock { self.token = token } }
  func remove() { lock.withLock { token = nil } }
}

func freshSettings() -> UserDefaults {
  UserDefaults(suiteName: "rosace-test-\(UUID().uuidString)")!
}

enum Sample {
  static let id = String(repeating: "a", count: 32)

  static func song(_ id: String = id, title: String = "A", opened: Double = 1) -> String {
    #"{"id":"\#(id)","title":"\#(title)","artist":null,"duration":4,"created_at":0,"#
      + #""last_opened_at":\#(opened),"analyzed":["beats","chords","stems"],"tuning":"auto","capo":2}"#
  }

  /// Two bars, G and then D, as the Mac would send them.
  static func save(in store: SongStore, sound: [Float]? = nil) throws {
    let beats = (0..<8).map {
      #"{"time":\#(Double($0) / 2),"position":\#($0 % 4 + 1),"confidence":null}"#
    }
    func write(_ text: String, _ item: SongItem) throws {
      try store.write(Data(text.utf8), as: item, of: id)
    }
    try write(song(), .details)
    try write(
      #"{"beats":[\#(beats.joined(separator: ","))],"measures":["#
        + #"{"number":1,"start":0,"end":2,"beats":4},{"number":2,"start":2,"end":4,"beats":4}],"#
        + #""tempo":{"bpm":120,"points":[],"varies":false},"beats_per_measure":4}"#, .beats)
    for level in ["simple", "beginner"] {
      try write(
        #"{"level":"\#(level)","chords":["#
          + #"{"start":0,"end":2,"label":"G:maj","root":"G","quality":"maj","confidence":0.9},"#
          + #"{"start":2,"end":4,"label":"D:maj","root":"D","quality":"maj","confidence":0.9}]}"#,
        .chords(ChordLevel(rawValue: level)!))
    }
    try store.write(Data(repeating: 100, count: 1600), as: .peaks, of: id)
    if let sound {
      _ = Signals.write(sound, to: store.root.appending(path: id), name: "audio.flac")
    }
  }
}

@Suite struct StoreTests {
  @Test func idsCannotLeaveTheFolder() {
    #expect(SongStore.isValid(Sample.id))
    for id in [
      "../../etc", "", String(repeating: "g", count: 32), String(repeating: "a", count: 31),
    ] {
      #expect(!SongStore.isValid(id))
    }
    let list = "[\(Sample.song()),\(Sample.song("../../evil"))]"
    #expect(SongStore.decodeList(Data(list.utf8))?.map(\.id) == [Sample.id])
  }

  @Test func aSongIsSavedOnceItsSoundIsHere() throws {
    let store = SongStore(root: Signals.folder())
    #expect(store.content(of: Sample.id) == nil)
    try Sample.save(in: store)
    #expect(store.content(of: Sample.id)?.chords[.simple]?.map(\.name.full) == ["G", "D"])
    #expect(store.saved().isEmpty)
    try store.write(Data([1]), as: .audio, of: Sample.id)
    #expect(store.saved().map(\.id) == [Sample.id])
    store.remove(Sample.id)
    #expect(store.saved().isEmpty)
  }

  @Test func aNewerMacIsNoProblem() throws {
    let text = Sample.song().replacingOccurrences(of: #""auto""#, with: #""banjo""#)
      .replacingOccurrences(of: #""capo""#, with: #""mood":"blue","capo""#)
    let song = try JSONDecoder.mac.decode(Song.self, from: Data(text.utf8))
    #expect(song.tuning == .unknown)
    #expect(shape(for: ChordEvent(named: "G:maj"), tuning: song.tuning, capo: 0) == nil)
  }
}

@MainActor
@Suite(.serialized) struct SessionTests {
  func session() async throws -> SongSession {
    let store = SongStore(root: Signals.folder())
    try Sample.save(in: store, sound: Signals.noise(Int(4 * Signals.rate)))
    let library = Library(store: store, vault: MemoryVault(), settings: freshSettings())
    #expect(library.connection == .none && library.saved == [Sample.id])
    let session = SongSession(
      song: library.songs[0], library: library, player: try Player(offline: nil),
      settings: freshSettings())
    await session.open()
    return session
  }

  @Test func aSavedSongOpensWithoutTheMac() async throws {
    let session = try await session()
    #expect(session.stage == .ready && session.canPlay && session.soundProblem == nil)
    #expect(session.now?.name.full == "G" && session.next?.name.full == "D")
    #expect(session.capo == 2 && session.shape(for: session.now)?.known == "F")
    #expect(session.bars.count == 2 && abs(session.duration - 4) < 0.001)
  }

  @Test func everythingFollowsThePosition() async throws {
    let session = try await session()
    session.nextBar()
    #expect(session.position == 2 && session.barIndex == 1 && session.now?.name.full == "D")
    #expect(session.next == nil)
    session.scrub(1.5)
    #expect(session.barIndex == 0 && session.now?.name.full == "G")
    session.scrub(99)
    session.endScrub()
    #expect(session.position == 4)
    session.previousBar()
    #expect(session.position == 2)
  }

  @Test func loops() async throws {
    let session = try await session()
    session.loopBars(1, 0)
    #expect(session.loop == LoopRange(0, 4, duration: 4) && session.isLooping)
    session.loopBars(0, 0)
    #expect(session.loopedBars?.first == 1 && session.loopedBars?.last == 1)
    session.seek(3)  // behind the loop: it is left, but remembered
    #expect(!session.isLooping && session.loop != nil)
    session.toggleLoop()
    #expect(session.isLooping && session.position == 0)
    session.toggleLoop()
    #expect(!session.isLooping)
  }

  @Test func choicesAreRemembered() async throws {
    let settings = freshSettings()
    let store = SongStore(root: Signals.folder())
    try Sample.save(in: store, sound: Signals.noise(44_100))
    let library = Library(store: store, vault: MemoryVault(), settings: settings)
    for (level, capo) in [(ChordLevel.simple, 2), (.beginner, 5)] {
      let session = SongSession(song: library.songs[0], library: library, settings: settings)
      await session.open()
      #expect(session.level == level && session.capo == capo)
      session.level = .beginner
      session.setCapo(5)
    }
  }
}
