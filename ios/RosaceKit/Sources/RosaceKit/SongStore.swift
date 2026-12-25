import Foundation

/// One thing the Mac knows about a song: where to ask for it, and the file it is kept in.
public enum SongItem: Hashable, Sendable {
  case details, beats, peaks, audio, stems
  case chords(ChordLevel)
  case stem(Stem)

  func path(_ song: String) -> String {
    let base = "api/songs/\(song)"
    return switch self {
    case .details: base
    case .beats: "\(base)/beats"
    case .chords(let level): "\(base)/chords?level=\(level.rawValue)"
    case .peaks: "\(base)/peaks"
    case .audio: "\(base)/audio"
    case .stems: "\(base)/stems"
    case .stem(let stem): "\(base)/stems/\(stem.rawValue)/audio"
    }
  }

  var filename: String {
    switch self {
    case .details: "song.json"
    case .beats: "beats.json"
    case .chords(let level): "chords-\(level.rawValue).json"
    case .peaks: "peaks.i8"
    case .audio: "audio.flac"
    case .stems: "stems.json"
    case .stem(let stem): "stem-\(stem.rawValue).flac"
    }
  }
}

/// Everything about a song that is on this iPhone.
public struct SongContent: Sendable {
  public var song: Song
  public var beats: BeatAnalysis
  public var chords: [ChordLevel: [ChordEvent]]
  public var peaks: [Int8]
  public var stems: StemAnalysis?
}

/// Songs on this iPhone, one folder for each. They work without the Mac.
public struct SongStore: Sendable {
  public let root: URL

  public init(root: URL) {
    self.root = root
    var root = root
    try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    // The Mac has them all, so they need no place in a backup.
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    try? root.setResourceValues(values)
  }

  public static var standard: SongStore {
    SongStore(root: .applicationSupportDirectory.appending(path: "Songs"))
  }

  /// A song id becomes a folder name, so it must be one the Mac really makes.
  static func isValid(_ id: String) -> Bool {
    id.count == 32 && id.allSatisfy { $0.isASCII && $0.isHexDigit }
  }

  func file(_ item: SongItem, of id: String) -> URL {
    precondition(Self.isValid(id))
    return root.appending(path: id).appending(path: item.filename)
  }

  func has(_ item: SongItem, of id: String) -> Bool {
    FileManager.default.fileExists(atPath: file(item, of: id).path)
  }

  func write(_ data: Data, as item: SongItem, of id: String) throws {
    let target = file(item, of: id)
    try FileManager.default.createDirectory(
      at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
    try data.write(to: target, options: .atomic)
  }

  func read(_ item: SongItem, of id: String) -> Data? {
    try? Data(contentsOf: file(item, of: id))
  }

  func remove(_ item: SongItem, of id: String) {
    try? FileManager.default.removeItem(at: file(item, of: id))
  }

  public func remove(_ id: String) {
    try? FileManager.default.removeItem(at: root.appending(path: id))
  }

  /// The songs that can be played here without the Mac.
  public func saved() -> [Song] {
    let folders = (try? FileManager.default.contentsOfDirectory(atPath: root.path)) ?? []
    return folders.filter { Self.isValid($0) && has(.audio, of: $0) }.compactMap { id in
      read(.details, of: id).flatMap { try? JSONDecoder.mac.decode(Song.self, from: $0) }
    }
  }

  /// Nil until the chords are here.
  public func content(of id: String) -> SongContent? {
    let decoder = JSONDecoder.mac
    guard let song = read(.details, of: id).flatMap({ try? decoder.decode(Song.self, from: $0) }),
      let beats = read(.beats, of: id).flatMap({ try? decoder.decode(BeatAnalysis.self, from: $0) })
    else { return nil }
    var chords: [ChordLevel: [ChordEvent]] = [:]
    for level in ChordLevel.allCases {
      guard let data = read(.chords(level), of: id),
        let found = try? decoder.decode(ChordAnalysis.self, from: data)
      else { return nil }
      chords[level] = spelled(found.chords)
    }
    let peaks = read(.peaks, of: id)?.map { Int8(bitPattern: $0) } ?? []
    let stems = read(.stems, of: id).flatMap { try? decoder.decode(StemAnalysis.self, from: $0) }
    return SongContent(song: song, beats: beats, chords: chords, peaks: peaks, stems: stems)
  }

  func hasAllStems(_ stems: StemAnalysis, of id: String) -> Bool {
    stems.stems.allSatisfy { has(.stem($0), of: id) }
  }

  // The list of the Mac, for when it cannot be reached.

  private var listFile: URL { root.appending(path: "library.json") }

  func writeList(_ data: Data) throws { try data.write(to: listFile, options: .atomic) }

  func list() -> [Song] {
    (try? Data(contentsOf: listFile)).flatMap(Self.decodeList) ?? []
  }

  static func decodeList(_ data: Data) -> [Song]? {
    (try? JSONDecoder.mac.decode([Song].self, from: data))?.filter { isValid($0.id) }
  }

  func forgetList() { try? FileManager.default.removeItem(at: listFile) }
}
