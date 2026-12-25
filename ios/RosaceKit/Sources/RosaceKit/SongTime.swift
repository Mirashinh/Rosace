import Foundation

// The rules of frontend/src/music/time.ts, checked against them by the tests.

public struct LoopRange: Codable, Hashable, Sendable {
  public var start: Double
  public var end: Double

  static let shortest = 0.2

  /// Nil if the two moments are too close together to repeat.
  public init?(_ a: Double, _ b: Double, duration: Double) {
    let (start, end) = (max(min(a, b), 0), min(max(a, b), duration))
    guard end - start >= Self.shortest else { return nil }
    (self.start, self.end) = (start, end)
  }

  /// Whether a bar belongs to it, judged by the middle of the bar.
  public func holds(_ bar: Measure) -> Bool {
    let middle = (bar.start + bar.end) / 2
    return middle >= start && middle < end
  }
}

/// 67.34 -> "1:07"
public func formatTime(_ seconds: Double, decimals: Int = 0) -> String {
  let unit = pow(10, Double(decimals))
  let ticks = (max(seconds, 0) * unit + 1e-6).rounded(.down)
  let minutes = Int(ticks / unit / 60)
  let rest = String(format: "%.\(decimals)f", ticks / unit - Double(minutes) * 60)
  let width = decimals > 0 ? 3 + decimals : 2
  return "\(minutes):" + String(repeating: "0", count: max(width - rest.count, 0)) + rest
}

/// Index of the last item starting at or before `time`, or nil.
public func index<Item>(in items: [Item], at time: Double, start: (Item) -> Double) -> Int? {
  var (low, high) = (0, items.count)
  while low < high {
    let middle = (low + high) / 2
    if start(items[middle]) <= time { low = middle + 1 } else { high = middle }
  }
  return low > 0 ? low - 1 : nil
}

public func snapToBeat(_ time: Double, _ beats: [BeatEvent]) -> Double {
  guard let last = beats.last else { return time }
  guard let next = beats.firstIndex(where: { $0.time >= time }) else { return last.time }
  if next == 0 { return beats[0].time }
  let (a, b) = (beats[next - 1].time, beats[next].time)
  return time - a < b - time ? a : b
}

private let fallbackStep = 5.0

/// Next bar, or five seconds ahead when bars are unknown.
public func nextPosition(_ time: Double, _ measures: [Measure], duration: Double) -> Double {
  if measures.isEmpty { return min(time + fallbackStep, duration) }
  return measures.first { $0.start > time + 0.05 }?.start ?? time
}

/// Start of this bar, or the previous one if we are already near the start.
public func previousPosition(_ time: Double, _ measures: [Measure], rate: Double) -> Double {
  if measures.isEmpty { return max(time - fallbackStep, 0) }
  guard let current = index(in: measures, at: time + 0.02, start: \.start) else { return 0 }
  // Judged in listening time, so it feels the same at every speed.
  if (time - measures[current].start) / rate >= 0.5 { return measures[current].start }
  return current > 0 ? measures[current - 1].start : 0
}

public enum Speed {
  public static let slowest = 0.25
  public static let fastest = 1.5
  public static let step = 0.05

  /// In whole hundredths, and never outside the limits.
  public static func allowed(_ rate: Double) -> Double {
    (min(max(rate, slowest), fastest) * 100).rounded() / 100
  }
}

/// Where the bars are in a grid of equal cells, to find the one under a finger.
public struct GridGeometry: Sendable {
  public var columns: Int
  public var cell: CGSize
  public var spacing: CGFloat

  public init(columns: Int, cell: CGSize, spacing: CGFloat) {
    (self.columns, self.cell, self.spacing) = (columns, cell, spacing)
  }

  /// The nearest cell, so that a finger that slips off an edge keeps its bar.
  public func index(at point: CGPoint, count: Int) -> Int {
    func place(_ value: CGFloat, _ size: CGFloat) -> Int {
      let step = size + spacing
      return step > 0 ? Int(((value + spacing / 2) / step).rounded(.down)) : 0
    }
    let column = min(max(place(point.x, cell.width), 0), columns - 1)
    let row = max(place(point.y, cell.height), 0)
    return min(max(row * columns + column, 0), max(count - 1, 0))
  }
}
