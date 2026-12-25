import RosaceKit
import SwiftUI

/// The whole song in bars. It follows the music. Tap a bar to go there; hold one and drag to loop.
struct BarGrid: View {
  var session: SongSession
  @State private var selection: ClosedRange<Int>?
  @State private var anchor = 0
  @State private var lastTouch = Date.distantPast
  @Environment(\.dynamicTypeSize) private var typeSize
  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @ScaledMetric(relativeTo: .title3) private var height = 58.0

  private static let spacing = 7.0

  var body: some View {
    GeometryReader { box in
      let columns = typeSize.isAccessibilitySize ? 2 : 4
      let width = (box.size.width - Self.spacing * Double(columns - 1)) / Double(columns)
      let cell = CGSize(width: max(width, 1), height: height)
      let geometry = GridGeometry(columns: columns, cell: cell, spacing: Self.spacing)
      ScrollViewReader { scroll in
        ScrollView {
          LazyVGrid(
            columns: Array(
              repeating: GridItem(.fixed(cell.width), spacing: Self.spacing), count: columns),
            spacing: Self.spacing
          ) {
            ForEach(session.bars.indices, id: \.self) { i in
              BarCell(
                bar: session.bars[i], size: cell, isNow: i == session.barIndex,
                isLooped: isLooped(i), note: note(i)
              )
              .onTapGesture { session.seek(session.bars[i].measure.start) }
              .accessibilityAction { session.seek(session.bars[i].measure.start) }
              .accessibilityAction(named: "Loop this bar") { session.loopBars(i, i) }
            }
          }
          .gesture(
            HoldAndDrag { place, phase in
              select(geometry.index(at: place, count: session.bars.count), phase)
            }
          )
          .padding(.vertical, 6)
        }
        .scrollIndicators(.hidden)
        .onScrollPhaseChange { _, phase in
          if phase == .interacting || phase == .decelerating { lastTouch = .now }
        }
        .onChange(of: session.barIndex) { _, now in
          // Somebody who just looked ahead is left alone for a moment.
          guard let now, selection == nil, lastTouch.timeIntervalSinceNow < -3 else { return }
          withAnimation(reduceMotion || !session.isPlaying ? nil : .easeInOut(duration: 0.35)) {
            scroll.scrollTo(now, anchor: .center)
          }
        }
        .onAppear { session.barIndex.map { scroll.scrollTo($0, anchor: .center) } }
      }
    }
    .sensoryFeedback(.selection, trigger: selection) { $1 != nil }
  }

  private func isLooped(_ i: Int) -> Bool {
    if let selection { return selection.contains(i) }
    return session.isLooping && session.loop?.holds(session.bars[i].measure) == true
  }

  /// A bar with another number of beats than usual. The first and last are often incomplete.
  private func note(_ i: Int) -> String? {
    let bar = session.bars[i].measure
    guard let usual = session.beatsPerMeasure, bar.number > 0, i < session.bars.count - 1,
      bar.beats != usual
    else { return nil }
    return "\(bar.beats) \(bar.beats == 1 ? "beat" : "beats")"
  }

  private func select(_ bar: Int, _ phase: HoldAndDrag.Phase) {
    switch phase {
    case .began:
      anchor = bar
      selection = bar...bar
    case .moved:
      let range = min(anchor, bar)...max(anchor, bar)
      if selection != range { selection = range }
    case .ended:
      if let selection { session.loopBars(selection.lowerBound, selection.upperBound) }
      selection = nil
    case .cancelled:
      selection = nil
    }
  }
}

/// A long press that goes on as a drag. The recognizer of UIKit leaves scrolling alone until then.
private struct HoldAndDrag: UIGestureRecognizerRepresentable {
  enum Phase { case began, moved, ended, cancelled }
  var act: (CGPoint, Phase) -> Void

  func makeUIGestureRecognizer(context: Context) -> UILongPressGestureRecognizer {
    let press = UILongPressGestureRecognizer()
    press.minimumPressDuration = 0.3
    return press
  }

  func handleUIGestureRecognizerAction(_ press: UILongPressGestureRecognizer, context: Context) {
    let phase: Phase? =
      switch press.state {
      case .began: .began
      case .changed: .moved
      case .ended: .ended
      case .cancelled, .failed: .cancelled
      default: nil
      }
    if let phase { act(context.converter.localLocation, phase) }
  }
}

private struct BarCell: View {
  var bar: Bar
  var size: CGSize
  var isNow: Bool
  var isLooped: Bool
  var note: String?

  private static let margin = 8.0

  var body: some View {
    let inner = size.width - 2 * Self.margin
    ZStack(alignment: .topLeading) {
      HStack(spacing: 3) {
        Text(bar.measure.number > 0 ? "\(bar.measure.number)" : "·")
        if let note { Text(note).lineLimit(1).minimumScaleFactor(0.7) }
      }
      .font(.caption2.monospacedDigit())
      .foregroundStyle(isNow ? Color.white.opacity(0.75) : Color.faint)
      .padding(.top, 5)

      names(inner).frame(width: inner, height: size.height, alignment: .leading).offset(y: 3)
      rests(inner)

      HStack(spacing: 3) {
        ForEach(0..<min(bar.measure.beats, 12), id: \.self) { _ in
          Capsule().fill(isNow ? Color.white.opacity(0.45) : Color.raised).frame(height: 3)
        }
      }
      .frame(width: inner, height: size.height - 7, alignment: .bottom)
    }
    .padding(.horizontal, Self.margin)
    .frame(width: size.width, height: size.height, alignment: .topLeading)
    .foregroundStyle(isNow ? Color.white : Color.ink)
    .background(isNow ? Color.roseFill : isLooped ? Color.roseSoft : Color.card)
    .clipShape(.rect(cornerRadius: 12))
    .overlay {
      if !isNow { RoundedRectangle(cornerRadius: 12).strokeBorder(Color.line, lineWidth: 0.5) }
    }
    .contentShape(.rect)
    .accessibilityElement()
    .accessibilityLabel(spoken)
    .accessibilityAddTraits(isNow ? [.isButton, .isSelected] : .isButton)
    .accessibilityHint("Goes to this bar")
  }

  /// Each name begins where its chord does, and gets the room until the next one.
  private func names(_ inner: Double) -> some View {
    let names = bar.named
    return ZStack(alignment: .leading) {
      ForEach(names.indices, id: \.self) { i in
        let end = i + 1 < names.count ? names[i + 1].offset : 1
        let isQuiet = names[i].held || names[i].chord.root == nil
        ChordText(chord: names[i].chord, size: names.count > 1 ? 17 : 21)
          .opacity(isQuiet ? 0.5 : 1)
          .frame(width: max((end - names[i].offset) * inner - 3, 14), alignment: .leading)
          .offset(x: names[i].offset * inner)
      }
    }
  }

  private func rests(_ inner: Double) -> some View {
    let beats = Double(max(bar.measure.beats, 1))
    let taken = Set(bar.named.map { Int(($0.offset * beats).rounded()) })
    return ForEach(bar.rests.filter { !taken.contains($0) }, id: \.self) { beat in
      QuarterRest().opacity(0.5).frame(width: 8, height: 20)
        .offset(x: (Double(beat) + 0.5) / beats * inner - 4, y: size.height / 2 - 7)
    }
  }

  private var spoken: String {
    let name = bar.measure.number > 0 ? "Bar \(bar.measure.number)" : "Pickup"
    let chords = bar.named.map(\.chord.spokenName)
    return ([name] + chords + (bar.rests.isEmpty ? [] : ["with rests"])).joined(separator: ", ")
  }
}

private nonisolated struct QuarterRest: Shape {
  func path(in rect: CGRect) -> Path {
    func p(_ x: Double, _ y: Double) -> CGPoint {
      CGPoint(x: rect.minX + x / 46 * rect.width, y: rect.minY + y / 120 * rect.height)
    }
    var path = Path()
    path.move(to: p(17, 0))
    path.addLine(to: p(43, 30))
    path.addCurve(to: p(27, 60), control1: p(34, 40), control2: p(27, 48))
    path.addCurve(to: p(46, 98), control1: p(27, 72), control2: p(36, 86))
    path.addCurve(to: p(23, 120), control1: p(30, 91), control2: p(14, 96))
    path.addCurve(to: p(27, 84), control1: p(8, 108), control2: p(-2, 84))
    path.addLine(to: p(8, 52))
    path.addCurve(to: p(28, 24), control1: p(18, 44), control2: p(28, 34))
    path.addCurve(to: p(17, 0), control1: p(28, 16), control2: p(22, 8))
    path.closeSubpath()
    return path
  }
}
