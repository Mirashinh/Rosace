import Foundation

/// What the Mac sends. It mirrors `backend/src/rosace/schemas.py`; all times are seconds in the
/// recording.
public struct Song: Codable, Identifiable, Hashable, Sendable {
  public var id: String
  public var title: String
  public var artist: String?
  public var duration: Double
  public var createdAt: Double
  public var lastOpenedAt: Double?
  public var analyzed: [String]
  public var tuning: Tuning
  /// Fret of the capo, 0 without one.
  public var capo: Int

  public var hasChords: Bool { analyzed.contains("chords") && analyzed.contains("beats") }
  /// Whether the Mac has separated the instruments.
  public var hasStems: Bool { analyzed.contains("stems") }
  var recent: Double { lastOpenedAt ?? createdAt }
}

public enum Tuning: String, Codable, Sendable {
  case auto, standard, dadgad
  case dropD = "drop_d"
  case halfDown = "half_down"
  case wholeDown = "whole_down"
  case openG = "open_g"
  case openD = "open_d"
  /// A tuning that a newer Rosace on the Mac knows. No shapes are shown rather than wrong ones.
  case unknown

  public init(from decoder: Decoder) throws {
    let name = try decoder.singleValueContainer().decode(String.self)
    self = Tuning(rawValue: name) ?? .unknown
  }
}

public enum ChordLevel: String, Codable, CaseIterable, Sendable {
  case simple, beginner
}

public struct ChordEvent: Codable, Hashable, Sendable {
  public var start: Double
  public var end: Double
  /// The model's own name, for example "A:min7", or "N" for no chord.
  public var label: String
  public var root: String?
  public var quality: String?
  /// Set by `spelled`: whether black keys are written with flats in this song.
  public var flats = false

  enum CodingKeys: CodingKey { case start, end, label, root, quality }

  public init(start: Double, end: Double, label: String, root: String?, quality: String?) {
    (self.start, self.end, self.label) = (start, end, label)
    (self.root, self.quality) = (root, quality)
  }
}

public struct ChordAnalysis: Codable, Sendable {
  public var chords: [ChordEvent]
  public var level: ChordLevel
}

public struct BeatEvent: Codable, Hashable, Sendable {
  public var time: Double
  /// 1 is the first of a bar.
  public var position: Int?
}

public struct Measure: Codable, Hashable, Sendable {
  /// 0 is a pickup before the first bar.
  public var number: Int
  public var start: Double
  public var end: Double
  public var beats: Int
}

public struct BeatAnalysis: Codable, Sendable {
  public struct Tempo: Codable, Sendable { public var bpm: Double? }
  public var beats: [BeatEvent]
  public var measures: [Measure]
  public var tempo: Tempo
  public var beatsPerMeasure: Int?
}

public enum Stem: String, Codable, CaseIterable, Sendable {
  case guitar, vocals, bass, drums, piano, other
}

public struct StemAnalysis: Codable, Sendable {
  public struct Run: Codable, Sendable { public var id: String }
  /// Together they add up to the recording, sample by sample.
  public var stems: [Stem]
  /// Which separation this is. Another one means other files.
  public var run: Run
}

extension JSONDecoder {
  static var mac: JSONDecoder {
    let decoder = JSONDecoder()
    decoder.keyDecodingStrategy = .convertFromSnakeCase
    return decoder
  }
}
