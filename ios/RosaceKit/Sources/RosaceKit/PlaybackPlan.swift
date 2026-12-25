/// Which samples of the recording follow each other, from one press of "play" to the next change.
///
/// The same plan tells the players what to play and the screen where the music is, so the two
/// cannot disagree. Everything is counted in samples of the recording ("frames").
struct PlaybackPlan: Equatable, Sendable {
  let start: Int
  let length: Int
  /// Nil without a loop, and also when playback starts behind it: then the loop is left alone.
  let loop: Range<Int>?

  init(start: Int, length: Int, loop: Range<Int>? = nil) {
    let first = min(max(start, 0), length)
    let inside = loop.map { $0.clamped(to: 0..<length) }
    self.start = first
    self.length = length
    self.loop = inside.flatMap { !$0.isEmpty && first < $0.upperBound ? $0 : nil }
  }

  /// The passages to play, one after the other. With a loop they never end.
  func run(_ number: Int) -> Range<Int>? {
    guard let loop else { return number == 0 && start < length ? start..<length : nil }
    return number == 0 ? start..<loop.upperBound : loop
  }

  /// Where in the recording the music is after this many frames were played.
  func position(after played: Int) -> Int {
    let reached = start + max(played, 0)
    guard let loop, reached >= loop.upperBound else { return min(reached, length) }
    return loop.lowerBound + (reached - loop.upperBound) % loop.count
  }

  func isOver(after played: Int) -> Bool {
    loop == nil && start + played >= length
  }
}
