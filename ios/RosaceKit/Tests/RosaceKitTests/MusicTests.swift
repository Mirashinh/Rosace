import Foundation
import Testing

@testable import RosaceKit

/// The answers of the Mac's interface, written down by frontend/src/music/iphone.test.ts.
struct Answers: Decodable {
  struct Loop: Decodable {
    var from: [Double]
    var loop: [Double]?
  }
  struct Chord: Decodable {
    var start: Double
    var end: Double
    var label: String
    var event: ChordEvent { ChordEvent(start: start, end: end, named: label) }
  }
  struct BarAnswer: Decodable {
    struct Placed: Decodable {
      var label: String
      var offset: Double
      var held: Bool
      init(from decoder: Decoder) throws {
        var list = try decoder.unkeyedContainer()
        label = try list.decode(String.self)
        offset = try list.decode(Double.self)
        held = try list.decode(Int.self) == 1
      }
    }
    var chords: [Placed]
    var rests: [Int]
  }
  struct Song: Decodable {
    var end: Double
    var levels: [Int]
    var beats: [BeatEvent]
    var measures: [Measure]
    var chords: [Chord]
    var names: [String]
    var rests: [Double]
    var bars: [BarAnswer]
    var moves: [[Double]]
  }
  struct Time: Decodable {
    var seconds: Double
    var precise: String
    var plain: String
    init(from decoder: Decoder) throws {
      var list = try decoder.unkeyedContainer()
      seconds = try list.decode(Double.self)
      precise = try list.decode(String.self)
      plain = try list.decode(String.self)
    }
  }
  var names: [String: [String]]
  var shapes: [String: [String]]
  var capos: [Int]
  var times: [Time]
  var loops: [Loop]
  var songs: [Song]

  static let all: Answers = {
    let file = Bundle.module.url(
      forResource: "music", withExtension: "json", subdirectory: "Fixtures")!
    return try! JSONDecoder().decode(Answers.self, from: Data(contentsOf: file))
  }()
}

extension ChordEvent {
  init(start: Double = 0, end: Double = 1, named label: String) {
    let parts = label.split(separator: ":").map(String.init)
    let known = parts.count == 2
    self.init(
      start: start, end: end, label: label, root: known ? parts[0] : nil,
      quality: known ? parts[1] : nil)
  }
}

@Suite struct SameAsTheMac {
  @Test func chordNames() {
    #expect(Answers.all.names.count == 12 * 14 + 2)
    for (label, expected) in Answers.all.names {
      var chord = ChordEvent(named: label)
      #expect(chord.name.full == expected[0])
      chord.flats = true
      #expect(chord.name.full == expected[1])
    }
  }

  @Test func shapesWithEveryTuningAndCapo() {
    #expect(Answers.all.shapes.count == 12 * 14 * 5)
    for (key, expected) in Answers.all.shapes {
      let parts = key.split(separator: " ").map(String.init)
      for (capo, answer) in zip(Answers.all.capos, expected) {
        let found = shape(
          for: ChordEvent(named: parts[0]), tuning: Tuning(rawValue: parts[1])!, capo: capo)
        let text = found.map {
          $0.frets.map(String.init).joined(separator: " ") + "|" + ($0.known ?? "")
        }
        #expect((text ?? "") == answer, "\(key), capo \(capo)")
      }
    }
  }

  @Test func timesAndLoops() {
    for time in Answers.all.times {
      #expect(formatTime(time.seconds, decimals: 1) == time.precise)
      #expect(formatTime(time.seconds) == time.plain)
    }
    for loop in Answers.all.loops {
      let made = LoopRange(loop.from[0], loop.from[1], duration: loop.from[2])
      #expect(made.map { [$0.start, $0.end] } == loop.loop)
    }
  }

  @Test(arguments: 0..<4) func wholeSongs(number: Int) {
    let song = Answers.all.songs[number]
    let chords = song.chords.map(\.event)
    #expect(spelled(chords).map(\.name.full) == song.names)

    // The same invented recording as in the other test.
    let count = Int((song.end * 200).rounded(.up))
    let peaks = (0..<count).flatMap { k -> [Int8] in
      let beat = song.beats.lastIndex { $0.time <= Double(k) / 200 }
      let level = Int8(beat.map { song.levels[$0] } ?? 70)
      return [-level, level]
    }
    let rests = findRests(song.beats, end: song.end, peaks: peaks)
    #expect(rests == Set(song.rests) && !rests.isEmpty)

    let bars = layOutBars(song.measures, chords: chords, beats: song.beats, silent: rests)
    #expect(bars.count == song.bars.count)
    for (bar, expected) in zip(bars, song.bars) {
      #expect(bar.rests == expected.rests)
      #expect(bar.chords.map(\.chord.label) == expected.chords.map(\.label))
      #expect(bar.chords.map(\.held) == expected.chords.map(\.held))
      #expect(zip(bar.chords, expected.chords).allSatisfy { abs($0.offset - $1.offset) < 1e-5 })
    }
    for move in song.moves {
      let time = move[0]
      #expect(nextPosition(time, song.measures, duration: song.end) == move[1])
      #expect(previousPosition(time, song.measures, rate: 1) == move[2])
      #expect(previousPosition(time, song.measures, rate: 0.5) == move[3])
      #expect(snapToBeat(time, song.beats) == move[4])
      #expect(nextPosition(time, [], duration: song.end) == move[5])
      #expect(previousPosition(time, [], rate: 1) == move[6])
    }
  }
}

@Test func theBarUnderAFinger() {
  let grid = GridGeometry(columns: 4, cell: CGSize(width: 80, height: 60), spacing: 8)
  func bars(_ points: [(Double, Double)]) -> [Int] {
    points.map { grid.index(at: CGPoint(x: $0.0, y: $0.1), count: 10) }
  }
  let inside: [Int] = bars([(0, 0), (79, 59), (88, 0), (343, 10), (0, 68), (100, 140)])
  #expect(inside == [0, 0, 1, 3, 4, 9] as [Int])
  #expect(bars([(-50, -50), (900, 10), (0, 9000)]) == [0, 3, 9] as [Int])
}

@Test func theOutlineKeepsTheLoudestMoments() {
  var peaks = [Int8](repeating: 0, count: 2000)
  (peaks[900], peaks[1999]) = (-128, 64)
  let outline: [Double] = [0, 0, 0, 0, 1, 0, 0, 0, 0, 0.5]
  #expect(waveform(peaks, lines: 10) == outline)
  #expect(waveform([], lines: 10).isEmpty)
  #expect(waveform([1, 2], lines: 3).count == 3)
}

@Test func spokenNames() {
  #expect(ChordEvent(named: "Gb:min7").spokenName == "F sharp minor 7")
  #expect(ChordEvent(named: "Eb:maj").spokenName == "E flat major")
  #expect(ChordEvent(named: "N").spokenName == "No chord")
}
