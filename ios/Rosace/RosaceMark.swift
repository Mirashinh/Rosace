import SwiftUI

/// One petal of the twelve, pointing up, in a square of 100.
private nonisolated struct Petal: Shape {
  func path(in rect: CGRect) -> Path {
    let scale = min(rect.width, rect.height) / 100
    func point(_ x: Double, _ y: Double) -> CGPoint {
      CGPoint(x: rect.midX + x * scale, y: rect.midY + y * scale)
    }
    var path = Path()
    path.move(to: point(0, -19))
    path.addCurve(to: point(0, -44), control1: point(6.5, -26), control2: point(6.5, -37))
    path.addCurve(to: point(0, -19), control1: point(-6.5, -37), control2: point(-6.5, -26))
    path.closeSubpath()
    return path
  }
}

/// The app's mark: the ornament around a sound hole. Its petals fill with `progress`; while nobody
/// knows how long it takes, they light up in turn.
struct RosaceMark: View {
  var size: CGFloat
  var progress = 1.0
  var isWaiting = false
  @Environment(\.accessibilityReduceMotion) private var reduceMotion

  private static let petals = 12
  private static let round = 1.8  // seconds

  var body: some View {
    TimelineView(.animation(minimumInterval: 1 / 30, paused: !isWaiting || reduceMotion)) { time in
      ZStack {
        Circle().stroke(lineWidth: size * 0.015).opacity(0.35).padding(size * 0.02)
        ForEach(0..<Self.petals, id: \.self) { petal in
          Petal()
            .rotation(.degrees(Double(petal) * 30))
            .opacity(opacity(petal, at: time.date.timeIntervalSinceReferenceDate))
        }
        Circle().stroke(lineWidth: size * 0.03).frame(width: size * 0.26, height: size * 0.26)
      }
    }
    .frame(width: size, height: size)
    .foregroundStyle(Color.rose)
    .animation(.easeOut(duration: 0.3), value: progress)
    .accessibilityHidden(true)
  }

  private func opacity(_ petal: Int, at time: Double) -> Double {
    guard isWaiting else {
      return Double(petal) < (progress * Double(Self.petals)).rounded() ? 1 : 0.18
    }
    if reduceMotion { return 0.5 }
    let phase = (time / Self.round - Double(petal) / Double(Self.petals))
      .truncatingRemainder(dividingBy: 1)
    let light = phase < 0.35 ? phase / 0.35 : (1 - phase) / 0.65
    return 0.22 + 0.78 * light
  }
}
