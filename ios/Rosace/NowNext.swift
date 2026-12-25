import RosaceKit
import SwiftUI

/// The chord to play now, and the one to get ready for. Below each other if there is room.
struct NowNext: View {
  var session: SongSession
  var isTall: Bool

  var body: some View {
    let now = Slot(
      label: "Now", chord: session.now, shape: session.shape(for: session.now), isMain: true)
    let next = Slot(label: "Next", chord: session.next, shape: session.shape(for: session.next))
    if isTall {
      VStack(spacing: 8) {
        now.frame(height: 164)
        next.frame(height: 84)
      }
    } else {
      HStack(spacing: 8) {
        now.containerRelativeFrame(.horizontal) { width, _ in (width - 40) * 0.6 }
        next
      }
      .frame(height: 132)
    }
  }
}

private struct Slot: View {
  var label: String
  var chord: ChordEvent?
  var shape: ChordShape?
  var isMain = false

  var body: some View {
    GeometryReader { box in
      let isWide = box.size.width > 260
      HStack(spacing: 8) {
        VStack(alignment: .leading, spacing: isMain ? 6 : 2) {
          Text(label).font(.footnote.weight(.medium)).opacity(0.75)
          if let chord, chord.root != nil {
            ChordText(chord: chord, size: isMain ? (isWide ? 80 : 52) : 32)
          } else {
            Text("–").font(.system(size: isMain ? 52 : 32, weight: .semibold)).opacity(0.4)
              .accessibilityLabel("No chord")
          }
          if let known = shape?.known {
            Text("Play \(known)").font(.footnote.weight(.medium)).opacity(0.75).lineLimit(1)
          }
        }
        Spacer(minLength: 0)
        if let shape {
          ChordDiagram(shape: shape)
            .frame(maxWidth: isMain ? (isWide ? 132 : 82) : (isWide ? 64 : 56))
        }
      }
      .padding(.horizontal, isWide ? 20 : 13)
      .padding(.vertical, 8)
      .frame(width: box.size.width, height: box.size.height)
    }
    .foregroundStyle(isMain ? Color.white : Color.ink)
    .background(isMain ? Color.roseFill : Color.roseMist, in: .rect(cornerRadius: 20))
    // The cards have a fixed height, so their text grows only as far as it fits.
    .dynamicTypeSize(...DynamicTypeSize.xxLarge)
    .accessibilityElement(children: .combine)
  }
}
