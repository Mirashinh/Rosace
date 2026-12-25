import Foundation

// The rules of frontend/src/music/chords.ts and tunings.ts, a second time. The tests compare
// both, chord by chord, through Fixtures/music.json.

private let suffixes = [
  "maj": "", "min": "m", "dim": "dim", "aug": "aug", "min6": "m6", "maj6": "6", "min7": "m7",
  "minmaj7": "m(maj7)", "maj7": "maj7", "7": "7", "dim7": "dim7", "hdim7": "m7♭5",
  "sus2": "sus2", "sus4": "sus4",
]

/// Spellings guitarists expect: F♯m and C♯m, but E♭ and B♭.
private let sharpIfMinor = ["Db": "C♯", "Ab": "G♯"]

private func isMinor(_ quality: String) -> Bool {
  ["min", "dim", "hdim"].contains { quality.hasPrefix($0) }
}

public struct ChordName: Hashable, Sendable {
  public var root: String
  /// Written smaller, the way chord charts are read at a glance.
  public var suffix: String
  public var full: String { root + suffix }
}

extension ChordEvent {
  public var name: ChordName {
    guard let root, let quality else {
      return ChordName(root: label == "N" ? "N.C." : "?", suffix: "")
    }
    let written: String
    if root == "Gb", !flats {
      written = "F♯"
    } else if !flats, isMinor(quality), let sharp = sharpIfMinor[root] {
      written = sharp
    } else {
      written = root.replacingOccurrences(of: "b", with: "♭")
    }
    return ChordName(root: written, suffix: suffixes[quality] ?? quality)
  }

  /// What VoiceOver says: "F sharp minor 7".
  public var spokenName: String {
    guard root != nil, let quality else { return "No chord" }
    let kinds = [
      "maj": "major", "min": "minor", "dim": "diminished", "aug": "augmented",
      "min6": "minor 6", "maj6": "6", "min7": "minor 7", "minmaj7": "minor, major 7",
      "maj7": "major 7", "7": "7", "dim7": "diminished 7", "hdim7": "minor 7, flat 5",
      "sus2": "sus 2", "sus4": "sus 4",
    ]
    let root = name.root.replacingOccurrences(of: "♯", with: " sharp")
      .replacingOccurrences(of: "♭", with: " flat")
    return "\(root) \(kinds[quality] ?? quality)"
  }
}

/// Decide once for a whole song: in E flat it is A♭m, and never G♯m.
public func spelled(_ chords: [ChordEvent]) -> [ChordEvent] {
  func time(_ roots: Set<String>) -> Double {
    chords.reduce(0) { sum, chord in
      guard let root = chord.root, roots.contains(root), !isMinor(chord.quality ?? "") else {
        return sum
      }
      return sum + chord.end - chord.start
    }
  }
  let flats = time(["F", "Bb", "Eb", "Ab", "Db"]) > time(["G", "D", "A", "E", "B"])
  return chords.map { chord in
    var chord = chord
    chord.flats = flats
    return chord
  }
}

private let roots = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

private let open = [
  "C:maj": "x32010", "D:maj": "xx0232", "E:maj": "022100", "G:maj": "320003", "A:maj": "x02220",
  "D:min": "xx0231", "E:min": "022000", "A:min": "x02210",
  "C:7": "x32310", "D:7": "xx0212", "E:7": "020100", "G:7": "320001", "A:7": "x02020",
  "B:7": "x21202",
  "C:maj7": "x32000", "D:maj7": "xx0222", "F:maj7": "xx3210", "G:maj7": "320002",
  "A:maj7": "x02120",
  "D:min7": "xx0211", "E:min7": "020000", "A:min7": "x02010",
  "D:sus2": "xx0230", "A:sus2": "x02200",
  "D:sus4": "xx0233", "E:sus4": "022200", "A:sus4": "x02230",
]

/// Movable shapes with the root on the low E string, then on the A string.
private let movable = [
  "maj": ("022100", "x02220"), "min": ("022000", "x02210"),
  "dim": ("0120xx", "x0121x"), "aug": ("032110", "x03221"),
  "min6": ("022020", "x02212"), "maj6": ("022120", "x02222"),
  "min7": ("020000", "x02010"), "minmaj7": ("021000", "x02110"),
  "maj7": ("0x110x", "x02120"), "7": ("020100", "x02020"),
  "dim7": ("012020", "x01212"), "hdim7": ("0100xx", "x0101x"),
  "sus2": ("024400", "x02200"), "sus4": ("022200", "x02230"),
]

private func parse(_ shape: String) -> [Int] {
  shape.map { $0.wholeNumberValue ?? -1 }
}

/// A common, playable shape for a chord, from a table. The recording may use another.
func suggestVoicing(root: String, quality: String) -> [Int]? {
  if let known = open["\(root):\(quality)"] { return parse(known) }
  guard let shapes = movable[quality], let pitch = roots.firstIndex(of: root) else { return nil }
  let onLowE = (pitch - 4 + 12) % 12 == 0 ? 12 : (pitch - 4 + 12) % 12
  let onA = (pitch - 9 + 12) % 12 == 0 ? 12 : (pitch - 9 + 12) % 12
  let (shape, fret) = onLowE < onA ? (shapes.0, onLowE) : (shapes.1, onA)
  return parse(shape).map { $0 < 0 ? $0 : $0 + fret }
}

public let highestCapo = 9

public struct ChordShape: Hashable, Sendable {
  /// Frets from the low E string to the high E string; -1 is a muted string.
  public var frets: [Int]
  /// The chord this shape is known as, if the capo or the tuning makes it sound different.
  public var known: String?
}

extension Tuning {
  /// How far the whole guitar is tuned down, or nil if its strings are not in the usual relation.
  var lowered: Int? {
    switch self {
    case .auto, .standard, .dropD: 0
    case .halfDown: 1
    case .wholeDown: 2
    case .dadgad, .openG, .openD, .unknown: nil
    }
  }
}

/// The shape to hold so that this chord sounds, on a guitar set up this way.
public func shape(for chord: ChordEvent, tuning: Tuning, capo: Int) -> ChordShape? {
  guard let root = chord.root, let quality = chord.quality, let lowered = tuning.lowered,
    let pitch = roots.firstIndex(of: root)
  else { return nil }
  let played = roots[((pitch + lowered - capo) % 12 + 12) % 12]
  guard var frets = suggestVoicing(root: played, quality: quality) else { return nil }
  if tuning == .dropD, frets[0] >= 0 {
    frets[0] += 2
    let fretted = frets.filter { $0 > 0 }
    if fretted.max()! - fretted.min()! > 4 { return nil }  // more than a hand can reach
  }
  let shape = ChordEvent(start: 0, end: 0, label: "", root: played, quality: quality)
  return ChordShape(frets: frets, known: played == root ? nil : shape.name.full)
}
