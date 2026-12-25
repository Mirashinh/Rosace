import RosaceKit
import SwiftUI

/// Everything that moves through the song, at the bottom, where a thumb is.
struct Dock: View {
  var session: SongSession
  @State private var showsSpeed = false

  var body: some View {
    VStack(spacing: 6) {
      Waveform(session: session)
      Times(session: session)
      if let problem = session.soundProblem {
        HStack(spacing: 12) {
          Text(problem).font(.footnote).foregroundStyle(Color.alert)
          Spacer(minLength: 0)
          if !session.canPlay {
            Button("Try again") { Task { await session.loadSound() } }.font(
              .footnote.weight(.semibold))
          }
        }
      }
      controls
    }
    .padding(.horizontal, 14)
    .padding(.top, 12)
    .padding(.bottom, 8)
    .background(Color.card, in: .rect(cornerRadius: 24))
    .shadow(color: .black.opacity(0.1), radius: 14, y: 4)
  }

  private var controls: some View {
    HStack {
      Button {
        showsSpeed = true
      } label: {
        Text(session.rate, format: .percent.precision(.fractionLength(0)))
          .font(.system(size: 15, weight: .semibold).monospacedDigit())
      }
      .buttonStyle(ControlButton(isOn: session.rate != 1))
      .accessibilityLabel("Speed")
      .accessibilityValue(Text(session.rate, format: .percent.precision(.fractionLength(0))))
      .popover(isPresented: $showsSpeed) {
        SpeedPicker(session: session).presentationCompactAdaptation(.popover)
      }
      Spacer()
      Button("Previous bar", systemImage: "backward.end.fill") { session.previousBar() }
        .buttonStyle(ControlButton())
      Spacer()
      playButton
      Spacer()
      Button("Next bar", systemImage: "forward.end.fill") { session.nextBar() }
        .buttonStyle(ControlButton())
      Spacer()
      Button(loopLabel, systemImage: "repeat") { session.toggleLoop() }
        .buttonStyle(ControlButton(isOn: session.isLooping))
        .accessibilityAddTraits(session.isLooping ? .isSelected : [])
    }
    .labelStyle(.iconOnly)
    .disabled(!session.canPlay)
  }

  @ViewBuilder private var playButton: some View {
    if session.canPlay || session.soundProblem != nil {
      Button(
        session.isPlaying ? "Pause" : "Play",
        systemImage: session.isPlaying ? "pause.fill" : "play.fill"
      ) { session.togglePlay() }
      .font(.system(size: 26))
      .foregroundStyle(.white)
      .frame(width: 66, height: 66)
      .background(Color.roseFill, in: .circle)
      .buttonStyle(.plain)
      .contentShape(.circle)
      .opacity(session.canPlay ? 1 : 0.35)
    } else {
      let progress = session.library.downloads[session.song.id]
      RosaceMark(size: 66, progress: progress ?? 0, isWaiting: (progress ?? 0) == 0)
        .accessibilityElement()
        .accessibilityLabel("Loading the sound")
        .accessibilityValue(Text(progress ?? 0, format: .percent.precision(.fractionLength(0))))
    }
  }

  private var loopLabel: String {
    session.isLooping ? "Turn loop off" : session.loop == nil ? "Loop this bar" : "Turn loop on"
  }
}

private struct Times: View {
  var session: SongSession

  var body: some View {
    HStack {
      Text(formatTime(session.position))
        .foregroundStyle(Color.ink)
        .frame(maxWidth: .infinity, alignment: .leading)
      Text(place).lineLimit(1).fixedSize()
      Text(formatTime(session.duration)).frame(maxWidth: .infinity, alignment: .trailing)
    }
    .font(.caption.weight(.medium).monospacedDigit())
    .foregroundStyle(Color.faint)
    .accessibilityElement(children: .combine)
  }

  private var place: String {
    if session.isLooping, let bars = session.loopedBars {
      return bars.first == bars.last
        ? "Looping bar \(bars.first)" : "Looping bars \(bars.first)–\(bars.last)"
    }
    guard let index = session.barIndex, session.measures.indices.contains(index) else { return "" }
    let number = session.measures[index].number
    return number > 0 ? "Bar \(number)" : "Pickup"
  }
}

/// The whole song at a glance. What was played is rose. Slide a finger over it to go somewhere.
private struct Waveform: View {
  var session: SongSession

  private static let step = 3.5  // points from one line to the next

  var body: some View {
    let head = session.duration > 0 ? session.position / session.duration : 0
    GeometryReader { box in
      Canvas { context, size in
        if session.isLooping, let loop = session.loop {
          let from = loop.start / session.duration * size.width
          let to = loop.end / session.duration * size.width
          let band = CGRect(x: from, y: 0, width: max(to - from, 2), height: size.height)
          context.fill(Path(roundedRect: band, cornerRadius: 4), with: .color(.roseSoft))
        }
        let outline = session.outline
        let count = Int(size.width / Self.step)
        for i in 0..<(outline.isEmpty ? 0 : count) {
          let part = i * outline.count / count..<max((i + 1) * outline.count / count, 1)
          let loudness = outline[part].max() ?? 0
          let x = Double(i) * Self.step
          let height = max(loudness * size.height, 2)
          let line = CGRect(x: x, y: (size.height - height) / 2, width: 2, height: height)
          context.fill(
            Path(roundedRect: line, cornerRadius: 1),
            with: .color(x < head * size.width ? .roseFill : .wave))
        }
        let playhead = CGRect(
          x: min(head * size.width, size.width - 2), y: 0, width: 2, height: size.height)
        context.fill(Path(roundedRect: playhead, cornerRadius: 1), with: .color(.rose))
      }
      .contentShape(.rect)
      .gesture(
        DragGesture(minimumDistance: 0)
          .onChanged { session.scrub($0.location.x / max(box.size.width, 1) * session.duration) }
          .onEnded { _ in session.endScrub() })
    }
    .frame(height: 40)
    .disabled(!session.canPlay)
    .accessibilityElement()
    .accessibilityLabel("Position")
    .accessibilityValue("\(formatTime(session.position)) of \(formatTime(session.duration))")
    .accessibilityAdjustableAction { $0 == .increment ? session.nextBar() : session.previousBar() }
  }
}

/// Slower or faster. The pitch stays the same.
private struct SpeedPicker: View {
  var session: SongSession

  var body: some View {
    let rate = Binding {
      session.rate
    } set: {
      session.setRate($0)
    }
    VStack(spacing: 14) {
      Text(session.rate, format: .percent.precision(.fractionLength(0)))
        .font(.title2.weight(.semibold).monospacedDigit())
      HStack(spacing: 12) {
        step("Slower", "minus", -Speed.step).disabled(session.rate <= Speed.slowest)
        Slider(value: rate, in: Speed.slowest...Speed.fastest, step: Speed.step) { Text("Speed") }
        step("Faster", "plus", Speed.step).disabled(session.rate >= Speed.fastest)
      }
      HStack(spacing: 8) {
        ForEach([0.5, 0.75, 1], id: \.self) { value in
          Button {
            session.setRate(value)
          } label: {
            Text(value, format: .percent.precision(.fractionLength(0)))
              .font(.subheadline.weight(.medium))
              .frame(maxWidth: .infinity, minHeight: 38)
              .background(session.rate == value ? Color.roseSoft : Color.raised, in: .capsule)
          }
          .foregroundStyle(session.rate == value ? Color.rose : Color.ink)
          .accessibilityAddTraits(session.rate == value ? .isSelected : [])
        }
      }
    }
    .padding(18)
    .frame(width: 300)
    .tint(.roseFill)
  }

  private func step(_ name: String, _ symbol: String, _ change: Double) -> some View {
    Button(name, systemImage: symbol) { session.setRate(session.rate + change) }
      .labelStyle(.iconOnly)
      .buttonStyle(ControlButton())
  }
}
