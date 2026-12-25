import Foundation
import Testing

@testable import RosaceKit

/// With a real Rosace on this Mac, over the network. `ios/end-to-end.sh` starts one and runs this.
@MainActor
@Suite(.serialized, .enabled(if: ProcessInfo.processInfo.environment["ROSACE_LINK"] != nil))
struct EndToEndTests {
  let link = ProcessInfo.processInfo.environment["ROSACE_LINK"].flatMap(PairingLink.init)

  @Test func aPhoneConnectsAndPlaysASongWithoutTheMac() async throws {
    let link = try #require(link)
    let store = SongStore(root: Signals.folder())
    let (vault, settings) = (MemoryVault(), freshSettings())
    let library = Library(store: store, vault: vault, settings: settings)

    // A wrong code, then the right one. It works only once.
    let wrong = PairingLink(address: link.address, code: link.code == "00000000" ? "1" : "00000000")
    await #expect(throws: MacError.codeRefused) {
      try await library.connect(wrong, deviceName: "Test")
    }
    try await library.connect(link, deviceName: "Test iPhone", patience: .zero)
    #expect(library.connection == .reachable && library.macName?.isEmpty == false)
    await #expect(throws: MacError.codeRefused) {
      try await library.connect(link, deviceName: "Test")
    }

    let song = try #require(library.songs.first { $0.hasChords && $0.hasStems })
    let session = SongSession(song: song, library: library, settings: settings)
    await session.open()
    #expect(session.stage == .ready && session.canPlay, "\(session.soundProblem ?? "")")
    #expect(abs(session.duration - song.duration) < 0.001)
    #expect(library.saved == [song.id] && library.downloads.isEmpty)
    print("Chords of \(song.title):", session.chords.map(\.name.full).joined(separator: " "))
    #expect(session.outline.count == 600 && session.outline.filter { $0 > 0.2 }.count > 200)
    print("Bars:", session.bars.count, "Now:", session.now?.name.full ?? "-")

    // All six instruments, which together are the recording.
    session.hear(.noGuitar)
    while session.wantedMix != nil { try await Task.sleep(for: .milliseconds(20)) }
    #expect(session.mix == .noGuitar && session.soundProblem == nil)

    let silent = try #require(library.songs.first { !$0.hasChords })
    let waiting = SongSession(song: silent, library: library, settings: settings)
    await waiting.open()
    #expect(waiting.stage == .withoutChords)

    // The next start of the app, at a place where the Mac is not.
    let away = try #require(MacAddress(host: "10.255.255.1"))
    settings.set(try JSONEncoder().encode(away), forKey: "mac")
    let later = Library(store: store, vault: vault, settings: settings)
    #expect(later.songs.count == library.songs.count && later.saved == [song.id])
    let offline = SongSession(song: song, library: later, settings: settings)
    let opening = Task { await offline.open() }
    try await Task.sleep(for: .seconds(1))
    #expect(offline.stage == .ready && offline.canPlay)  // without waiting for an answer
    await opening.value
    #expect(offline.chords == session.chords && later.connection == .notReachable)
  }

  @Test func aRemovedPhoneIsTold() async throws {
    let address = try #require(link).address
    let settings = freshSettings()
    settings.set(try JSONEncoder().encode(address), forKey: "mac")
    let library = Library(
      store: SongStore(root: Signals.folder()), vault: MemoryVault("wrong"), settings: settings)
    #expect(library.connection == .unknown)
    await library.refresh()
    #expect(library.connection == .refused && library.songs.isEmpty)
    library.disconnect()
    #expect(library.connection == .none)
  }
}
