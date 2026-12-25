import Foundation
import Observation

/// The songs of the connected Mac and those on this iPhone, as one list.
@MainActor
@Observable
public final class Library {
  public enum Connection: Equatable, Sendable {
    case none  // no Mac yet
    case unknown  // connected once, not asked yet
    case reachable
    case notReachable
    case refused  // the Mac removed this iPhone
  }

  public private(set) var songs: [Song] = []
  /// Ids of the songs that play without the Mac.
  public private(set) var saved: Set<String> = []
  public private(set) var connection: Connection
  public private(set) var macName: String?
  /// How far each download is, from 0 to 1.
  public private(set) var downloads: [String: Double] = [:]

  @ObservationIgnored public let store: SongStore
  @ObservationIgnored private let vault: TokenVault
  @ObservationIgnored private let settings: UserDefaults
  @ObservationIgnored private var client: MacClient?

  public init(
    store: SongStore = .standard, vault: TokenVault = KeychainVault(),
    settings: UserDefaults = .standard
  ) {
    (self.store, self.vault, self.settings) = (store, vault, settings)
    connection = .none
    if let data = settings.data(forKey: "mac"),
      let address = try? JSONDecoder().decode(MacAddress.self, from: data),
      let token = vault.read()
    {
      client = MacClient(address: address, token: token)
      connection = .unknown
      macName = settings.string(forKey: "macName")
    }
    arrange(store.list())
  }

  /// Songs from the Mac's last list, and saved ones that have left it. Latest use first.
  private func arrange(_ list: [Song]) {
    let here = store.saved()
    saved = Set(here.map(\.id))
    let known = Set(list.map(\.id))
    songs = (list + here.filter { !known.contains($0.id) }).sorted { $0.recent > $1.recent }
  }

  // MARK: The Mac

  /// Exchanges the code for a token. iOS may ask for permission meanwhile, which looks like a Mac
  /// that does not answer, so it keeps trying for a while.
  public func connect(_ link: PairingLink, deviceName: String, patience: Duration = .seconds(20))
    async throws
  {
    let asking = MacClient(address: link.address)
    let end = ContinuousClock.now + patience
    while true {
      do {
        let paired = try await asking.pair(code: link.code, name: deviceName)
        try vault.save(paired.token)
        settings.set(try JSONEncoder().encode(link.address), forKey: "mac")
        settings.set(paired.mac, forKey: "macName")
        client = MacClient(address: link.address, token: paired.token)
        macName = paired.mac
        connection = .unknown
        await refresh()
        return
      } catch MacError.notReachable where ContinuousClock.now < end {
        try await Task.sleep(for: .seconds(1))
      }
    }
  }

  /// Forgets the Mac. Songs that are saved here stay.
  public func disconnect() {
    vault.remove()
    settings.removeObject(forKey: "mac")
    settings.removeObject(forKey: "macName")
    store.forgetList()
    client = nil
    macName = nil
    connection = .none
    arrange([])
  }

  public func refresh() async {
    guard let client else { return }
    do {
      let data = try await client.songs()
      guard let list = SongStore.decodeList(data) else { throw MacError.unexpected(200) }
      try store.writeList(data)
      connection = .reachable
      arrange(list)
    } catch is CancellationError {
    } catch {
      note(error)
    }
  }

  private func note(_ error: Error) {
    if error as? MacError == .notConnected { connection = .refused }
    if error as? MacError == .notReachable { connection = .notReachable }
  }

  // MARK: One song

  /// Brings the chords and everything small up to date. Nil if the Mac has not found them yet.
  public func loadChords(of song: Song) async throws -> SongContent? {
    guard let client else { throw MacError.notReachable }
    do {
      let id = song.id
      async let details = client.read(.details, of: id)
      async let beats = client.read(.beats, of: id)
      async let simple = client.read(.chords(.simple), of: id)
      async let beginner = client.read(.chords(.beginner), of: id)
      async let peaks = client.read(.peaks, of: id)
      async let stems = client.read(.stems, of: id)
      let found: [(SongItem, Data)] = [
        (.details, try await details), (.beats, try await beats),
        (.chords(.simple), try await simple), (.chords(.beginner), try await beginner),
        (.peaks, try await peaks), (.stems, try await stems),
      ]
      connection = .reachable
      guard try JSONDecoder.mac.decode(ChordAnalysis?.self, from: found[2].1) != nil,
        try JSONDecoder.mac.decode(BeatAnalysis?.self, from: found[1].1) != nil
      else { return nil }

      let before = store.content(of: id)?.stems?.run.id
      for (item, data) in found { try store.write(data, as: item, of: id) }
      let content = store.content(of: id)
      if before != nil, content?.stems?.run.id != before {
        // The Mac separated the song again: these belong to the earlier separation.
        Stem.allCases.forEach { store.remove(.stem($0), of: id) }
      }
      return content
    } catch {
      note(error)
      throw error
    }
  }

  /// Makes the recording play without the Mac.
  public func loadSound(of id: String) async throws {
    try await load([.audio], of: id)
    arrange(store.list())
  }

  public func hasSound(_ id: String) -> Bool { store.has(.audio, of: id) }
  public func soundFile(_ id: String) -> URL { store.file(.audio, of: id) }
  public func stemFile(_ stem: Stem, _ id: String) -> URL { store.file(.stem(stem), of: id) }

  public func hasStems(_ stems: StemAnalysis, of id: String) -> Bool {
    store.hasAllStems(stems, of: id)
  }

  public func loadStems(_ stems: StemAnalysis, of id: String) async throws {
    try await load(stems.stems.map { .stem($0) }, of: id)
  }

  private func load(_ items: [SongItem], of id: String) async throws {
    guard let client else { throw MacError.notReachable }
    let missing = items.filter { !store.has($0, of: id) }
    guard !missing.isEmpty else { return }
    downloads[id] = 0
    defer { downloads[id] = nil }
    do {
      for (i, item) in missing.enumerated() {
        try await client.download(item, of: id, to: store.file(item, of: id)) { part in
          Task { @MainActor in
            // A late message must not bring a finished download back.
            guard let known = self.downloads[id] else { return }
            self.downloads[id] = max(known, (Double(i) + part) / Double(missing.count))
          }
        }
      }
    } catch {
      note(error)
      throw error
    }
  }

  public func removeFromPhone(_ id: String) {
    store.remove(id)
    arrange(store.list())
  }
}
