import RosaceKit
import SwiftUI

/// Root large, quality smaller: the way chord charts are read at a glance.
struct ChordText: View {
  var chord: ChordEvent
  var size: CGFloat

  var body: some View {
    let name = chord.name
    let suffix = Text(name.suffix).font(.system(size: size * 0.68, weight: .medium))
    Text("\(Text(name.root))\(suffix)")
      .font(.system(size: size, weight: .semibold))
      .tracking(size > 30 ? -size * 0.03 : 0)
      .lineLimit(1)
      .minimumScaleFactor(0.4)
      .accessibilityLabel(chord.spokenName)
  }
}

/// A common way to hold a chord, in the colour of the text around it. Drawn like on the Mac.
struct ChordDiagram: View {
  var shape: ChordShape

  private static let frets = 5
  static let ratio: CGFloat = 84 / 88

  var body: some View {
    Canvas { context, size in
      context.scaleBy(x: size.width / 84, y: size.height / 88)
      draw(in: &context)
    }
    .aspectRatio(Self.ratio, contentMode: .fit)
    .accessibilityElement()
    .accessibilityLabel(spoken)
  }

  private func draw(in context: inout GraphicsContext) {
    let (left, top, dx, dy) = (16.0, 16.0, 11.0, 13.0)
    let ink = GraphicsContext.Shading.foreground
    let fretted = shape.frets.filter { $0 > 0 }
    // Show the nut whenever the shape fits in the first frets.
    let base = (fretted.max() ?? 0) <= Self.frets ? 1 : fretted.min()!
    let x = { (string: Int) in left + Double(string) * dx }

    var faint = context
    faint.opacity = 0.45
    for i in 0...Self.frets {
      let isNut = i == 0 && base == 1
      let y = top + Double(i) * dy
      let line = Path { $0.addLines([CGPoint(x: x(0) - 0.5, y: y), CGPoint(x: x(5) + 0.5, y: y)]) }
      (isNut ? context : faint)
        .stroke(line, with: ink, style: .init(lineWidth: isNut ? 3 : 0.8, lineCap: .round))
    }
    var marks = context
    marks.opacity = 0.8
    for (string, fret) in shape.frets.enumerated() {
      let line = Path {
        $0.addLines([
          CGPoint(x: x(string), y: top), CGPoint(x: x(string), y: top + Double(Self.frets) * dy),
        ])
      }
      faint.stroke(line, with: ink, lineWidth: 1.3 - Double(string) * 0.1)
      let place = CGPoint(x: x(string), y: top - 8)
      if fret > 0 {
        let y = top + (Double(fret - base) + 0.5) * dy
        context.fill(circle(at: CGPoint(x: x(string), y: y), radius: 4.6), with: ink)
      } else if fret == 0 {
        marks.stroke(circle(at: place, radius: 2.7), with: ink, lineWidth: 1)
      } else {
        let cross = Path {
          $0.addLines([
            CGPoint(x: place.x - 2.2, y: place.y - 2.2),
            CGPoint(x: place.x + 2.2, y: place.y + 2.2),
          ])
          $0.addLines([
            CGPoint(x: place.x - 2.2, y: place.y + 2.2),
            CGPoint(x: place.x + 2.2, y: place.y - 2.2),
          ])
        }
        marks.stroke(cross, with: ink, lineWidth: 1)
      }
    }
    if base > 1 {
      marks.draw(
        Text("\(base)").font(.system(size: 9)), at: CGPoint(x: x(0) - 7, y: top + 0.5 * dy),
        anchor: .trailing)
    }
  }

  private func circle(at center: CGPoint, radius: Double) -> Path {
    Path(
      ellipseIn: CGRect(
        x: center.x - radius, y: center.y - radius, width: 2 * radius, height: 2 * radius))
  }

  private var spoken: String {
    let strings = shape.frets.map { $0 < 0 ? "muted" : $0 == 0 ? "open" : "\($0)" }
    return "Frets from the low E string: " + strings.joined(separator: ", ")
  }
}
