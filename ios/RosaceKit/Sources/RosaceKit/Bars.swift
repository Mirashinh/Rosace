import Foundation

// The rules of frontend/src/music/bars.ts and rests.ts, checked against them by the tests.

public struct BarChord: Hashable, Sendable {
  public var chord: ChordEvent
  /// Where in the bar it begins, from 0 to 1.
  public var offset: Double
  /// It started in an earlier bar and is still sounding.
  public var held: Bool
}

public struct Bar: Hashable, Sendable {
  public var measure: Measure
  public var chords: [BarChord]
  /// Beats of this bar, counted from 0, on which a silence starts or carries over.
  public var rests: [Int]

  /// A chord held over from the bar before is not worth naming if the bar opens in silence.
  public var named: [BarChord] { chords.filter { !$0.held || !rests.contains(0) } }
}

private let epsilon = 0.001

/// Lay chords out in bars for reading: each on its nearest beat, as a musician would write it.
/// Only this layout is rounded. The chord to play now keeps the detected time.
public func layOutBars(
  _ measures: [Measure], chords: [ChordEvent], beats: [BeatEvent], silent: Set<Double> = []
) -> [Bar] {
  let placed = chords.map { (chord: $0, at: snapToBeat($0.start, beats)) }
  var next = 0
  return measures.map { measure in
    while next < placed.count, placed[next].at < measure.start - epsilon { next += 1 }
    let held = next > 0 ? placed[next - 1].chord : nil
    var inside: [BarChord] = []
    while next < placed.count, placed[next].at < measure.end - epsilon {
      let offset = (placed[next].at - measure.start) / (measure.end - measure.start)
      inside.append(BarChord(chord: placed[next].chord, offset: max(offset, 0), held: false))
      next += 1
    }
    if let held, inside.first.map({ $0.offset > epsilon }) ?? true {
      inside.insert(BarChord(chord: held, offset: 0, held: true), at: 0)
    }
    let within = beats.filter {
      $0.time >= measure.start - epsilon && $0.time < measure.end - epsilon
    }
    let rests = within.indices.filter { i in
      silent.contains(within[i].time) && !(i > 0 && silent.contains(within[i - 1].time))
    }
    return Bar(measure: measure, chords: inside, rests: Array(rests))
  }
}

/// Pairs of lowest and highest sample in the peaks file, for each second.
public let peaksPerSecond = 200.0

/// Start times of the beats on which the recording falls silent, compared with the music around.
public func findRests(_ beats: [BeatEvent], end: Double, peaks: [Int8]) -> Set<Double> {
  let around = 16  // beats on each side
  let listen = 0.85  // the last part of a beat often holds the attack of the next one
  let limit = pow(10, -14.0 / 20)
  let levels = beats.indices.map { i in
    let beat = beats[i].time
    let next = i + 1 < beats.count ? beats[i + 1].time : end
    let from = Int((beat * peaksPerSecond).rounded())
    let to = Int(((beat + (next - beat) * listen) * peaksPerSecond).rounded())
    var sum = 0.0
    for k in from..<max(to, from) where k >= 0 && 2 * k + 1 < peaks.count {
      let loudest = max(-Double(peaks[2 * k]), Double(peaks[2 * k + 1]))
      sum += loudest * loudest
    }
    return (sum / Double(max(to - from, 1))).squareRoot()
  }
  var rests: Set<Double> = []
  for i in beats.indices {
    let near = levels[max(0, i - around)..<min(levels.count, i + around + 1)].sorted()
    if levels[i] < limit * near[near.count / 2] { rests.insert(beats[i].time) }
  }
  return rests
}

/// The outline of the sound for a small picture: one loudness from 0 to 1 for each line.
public func waveform(_ peaks: [Int8], lines: Int) -> [Double] {
  let pairs = peaks.count / 2
  guard lines > 0, pairs > 0 else { return [] }
  return (0..<lines).map { line in
    let from = line * pairs / lines
    let to = min(max((line + 1) * pairs / lines, from + 1), pairs)
    var loudest = 0
    for k in from..<to {
      loudest = max(loudest, abs(Int(peaks[2 * k])), abs(Int(peaks[2 * k + 1])))
    }
    return Double(loudest) / 128
  }
}
