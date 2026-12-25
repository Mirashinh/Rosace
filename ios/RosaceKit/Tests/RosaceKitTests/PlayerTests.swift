import AVFoundation
import Testing

@testable import RosaceKit

private let rate = Signals.rate

@Test func aPlanWithoutALoopPlaysToTheEnd() {
  let plan = PlaybackPlan(start: 100, length: 1000)
  #expect(plan.run(0) == 100..<1000)
  #expect(plan.run(1) == nil)
  #expect([-5, 0, 10, 899, 5000].map(plan.position) == [100, 100, 110, 999, 1000])
  #expect(!plan.isOver(after: 899) && plan.isOver(after: 900))
  #expect(PlaybackPlan(start: 1000, length: 1000).run(0) == nil)
}

@Test func aPlanWithALoopRunsIntoItAndStays() {
  let plan = PlaybackPlan(start: 100, length: 1000, loop: 300..<400)
  #expect([0, 1, 2, 900].map(plan.run) == [100..<400, 300..<400, 300..<400, 300..<400])
  #expect([0, 299, 300, 399, 400, 725].map(plan.position) == [100, 399, 300, 399, 300, 325])
  #expect(!plan.isOver(after: 1_000_000))
  // From behind the loop, the song just goes on. A loop outside the song is none.
  #expect(PlaybackPlan(start: 400, length: 1000, loop: 300..<400).loop == nil)
  #expect(PlaybackPlan(start: 0, length: 1000, loop: 2000..<3000).loop == nil)
  #expect(PlaybackPlan(start: 0, length: 1000, loop: 900..<3000).loop == 900..<1000)
}

/// The sound itself, taken from the engine without a loudspeaker.
@MainActor
@Suite(.serialized) struct SoundTests {
  func player(_ stems: [[Float]]) throws -> Player {
    let player = try Player(offline: AVAudioFormat(standardFormatWithSampleRate: rate, channels: 2))
    let folder = Signals.folder()
    try player.load(
      stems.enumerated().map { i, samples in
        .init(id: "\(i)", file: Signals.write(samples, to: folder, name: "\(i).flac"))
      })
    return player
  }

  func render(_ player: Player, frames: Int) async throws -> [Float] {
    var sound: [Float] = []
    while sound.count < frames {
      sound += try player.render(1024).left
      await Task.yield()  // lets the player hand on the next passage of a loop
    }
    return sound
  }

  /// Where in `recording` a passage comes from, by looking for the only place that fits.
  func place(of passage: ArraySlice<Float>, in recording: [Float], near: Int) -> (Int, Float) {
    let passage = Array(passage)
    return (max(near - 60, 0)..<min(near + 60, recording.count - passage.count)).map { start in
      (start, zip(passage, recording[start...]).map { abs($0 - $1) }.max()!)
    }.min { $0.1 < $1.1 }!
  }

  @Test func aLoopHasNoGapAndNeverMoves() async throws {
    let recording = Signals.noise(Int(rate * 3))
    let player = try player([recording])
    try player.setLoop(LoopRange(1, 1.25, duration: 3))
    try player.seek(0.9)
    try player.play()
    let sound = try await render(player, frames: Int(rate * 5))
    let plan = PlaybackPlan(
      start: Int(0.9 * rate), length: recording.count,
      loop: Int(1 * rate)..<Int((1.25 * rate).rounded()))
    // Every single sample is the one the plan names, through all sixteen repetitions.
    // The time-pitch unit fades in, so compare from a moment later on.
    let from = 5000
    let delay = (0..<400).first { shift in
      (from..<from + 400).allSatisfy {
        abs(sound[shift + $0] - recording[plan.position(after: $0)]) < 0.001
      }
    }
    let shift = try #require(delay)
    let wrong = (from..<(sound.count - shift)).filter {
      abs(sound[shift + $0] - recording[plan.position(after: $0)]) > 0.001
    }
    #expect(wrong.isEmpty, "\(wrong.count) samples, first at \(wrong.first ?? 0)")
  }

  @Test func instrumentsStayTogetherAndAddUp() async throws {
    let (a, b) = (Signals.noise(Int(rate * 2)), Signals.noise(Int(rate * 2), seed: 99))
    let player = try player([a, b, a.map { -$0 }])
    try player.setLoop(LoopRange(0.5, 0.9, duration: 2))
    try player.play()
    var sound = try await render(player, frames: Int(rate * 3))
    // The first and the third cancel out to the last sample, so only the second is left.
    #expect(place(of: sound[8000..<9000], in: b, near: 8000).1 < 0.001)
    player.setGain("1", 0)
    _ = try await render(player, frames: 8192)
    sound = try await render(player, frames: Int(rate))
    #expect(sound.allSatisfy { abs($0) < 0.0001 })
  }

  @Test func theSpeedChangesAndThePitchDoesNot() async throws {
    let tone = (0..<Int(rate * 8)).map { 0.5 * Float(sin(2 * .pi * 441 * Double($0) / rate)) }
    for speed in [0.25, 0.5, 1.5] {
      let player = try player([tone])
      player.setRate(speed)
      try player.play()
      let sound = try await render(player, frames: Int(rate * 3))[Int(rate)...]
      let crossings = zip(sound, sound.dropFirst()).filter { $0 < 0 && $1 >= 0 }.count
      let seconds = Double(sound.count) / rate
      #expect(abs(Double(crossings) / seconds - 441) < 3, "at \(speed)")
      let read = Double(player.framesTaken) / rate
      #expect(abs(read - 3 * speed) < 0.15, "at \(speed) it read \(read) s")
    }
  }

  @Test func itStopsAtTheEndAndStartsAgain() async throws {
    let player = try player([Signals.noise(Int(rate / 2))])
    try player.play()
    for _ in 0..<200 where player.isPlaying {
      _ = try player.render(1024)
      try await Task.sleep(for: .milliseconds(2))
    }
    #expect(!player.isPlaying && player.position == player.duration)
    try player.play()
    #expect(player.isPlaying && player.position < 0.1)
  }

  @Test func seekingBehindALoopLeavesIt() throws {
    let player = try player([Signals.noise(Int(rate * 4))])
    let loop = LoopRange(1, 2, duration: 4)
    try player.setLoop(loop)
    try player.seek(0.5)
    #expect(player.loop == loop && player.position == 0.5)
    try player.seek(3)
    #expect(player.loop == nil && player.position == 3)
    player.setRate(9)
    #expect(player.rate == 1.5)
  }
}

/// With the real sound output of this Mac, silenced: `ROSACE_SOUND=1 swift test`.
final class Heard: @unchecked Sendable {
  private let lock = NSLock()
  private var parts: [(AVAudioTime, [Float])] = []
  func add(_ buffer: AVAudioPCMBuffer, _ time: AVAudioTime) {
    lock.withLock { parts.append((time, buffer.left)) }
  }
  var all: [(AVAudioTime, [Float])] { lock.withLock { parts } }
  func loudest(_ from: Int) -> Float { all.dropFirst(from).flatMap(\.1).map(abs).max() ?? 0 }
}

@MainActor
@Suite(.serialized, .enabled(if: ProcessInfo.processInfo.environment["ROSACE_SOUND"] != nil))
struct LiveSoundTests {
  @Test func instrumentsStartOnTheSameSample() async throws {
    let noise = Signals.noise(Int(rate * 6))
    let folder = Signals.folder()
    let sources = (0..<6).map { i in
      let samples = i % 2 == 0 ? noise : noise.map { -$0 }
      return Player.Source(
        id: "\(i)", file: Signals.write(samples, to: folder, name: "\(i).flac"))
    }
    let player = Player()
    try player.load(sources)
    let heard = Heard()
    player.listen { buffer, time in heard.add(buffer, time) }
    // Pairs of opposite instruments: silence, but only if none is a single sample late.
    for (speed, place) in [(1.0, 0.0), (0.5, 2.0), (1.5, 1.0), (1.0, 3.0)] {
      player.setRate(speed)
      try player.seek(place)
      try player.play()
      try await Task.sleep(for: .seconds(0.5))
      try player.seek(place + 0.3)
      try await Task.sleep(for: .seconds(0.5))
      player.pause()
    }
    let together = heard.all.count
    let left = heard.all.flatMap(\.1).filter { abs($0) > 0.0001 }.count
    // While they are stopped, one after the other, a piece of some milliseconds may remain.
    #expect(together > 10 && left < 5000, "\(left) samples left over")
    // They really did play: one alone is loud.
    player.setGain("1", 0)
    try player.play()
    try await Task.sleep(for: .seconds(0.5))
    #expect(heard.loudest(together) > 0.3)
  }

  /// A whole session while it plays: loop, speed, other instruments, and a new audio output.
  @Test func aSessionPlaysThroughEveryChange() async throws {
    let store = SongStore(root: Signals.folder())
    try Sample.save(in: store, sound: Signals.noise(Int(4 * rate)))
    let library = Library(store: store, vault: MemoryVault(), settings: freshSettings())
    let player = Player()
    let session = SongSession(
      song: library.songs[0], library: library, player: player, settings: freshSettings())
    await session.open()
    player.listen { _, _ in }  // silences the loudspeaker

    func watch(_ seconds: Double) async throws -> [Double] {
      var places: [Double] = []
      let end = Date.now.addingTimeInterval(seconds)
      while Date.now < end {
        session.follow()
        places.append(session.position)
        try await Task.sleep(for: .milliseconds(10))
      }
      return places
    }

    session.loopBars(0, 0)
    session.setRate(1.5)
    session.seek(1.4)
    session.play()
    var places = try await watch(1.2)
    #expect(session.isPlaying && places.allSatisfy { $0 >= 0 && $0 < 2 })
    #expect(zip(places, places.dropFirst()).filter { $0 > $1 }.count == 1)  // it went back once
    #expect(session.barIndex == 0 && session.now?.name.full == "G")

    let before = session.position
    session.recover()
    places = try await watch(0.2)
    #expect(session.isPlaying && abs(places[0] - before) < 0.05)
    session.toggleLoop()
    session.setRate(1)
    session.seek(3.6)
    places = try await watch(0.9)
    #expect(!session.isPlaying && session.position == 4 && session.barIndex == 1)

    session.play()
    #expect(session.isPlaying && session.position < 0.05)
    // Again from the start, and at the pace of a clock.
    let started = Date.now
    places = try await watch(0.6)
    let ahead = session.position - Date.now.timeIntervalSince(started)
    #expect(session.isPlaying && ahead < 0 && ahead > -0.25, "\(ahead)")
    session.close()
    #expect(!session.isPlaying)
  }

  /// Clicks at known places: what does the player say at the moment each one is heard?
  @Test func thePositionIsWhatIsHeard() async throws {
    let clicks = stride(from: 0.5, to: 19.6, by: 0.5).map { $0 }
    let file = Signals.write(Signals.clicks(at: clicks, seconds: 20), to: Signals.folder())
    let player = Player()
    try player.load([.init(id: "song", file: file)])
    let heard = Heard()
    player.listen(afterStretch: true) { heard.add($0, $1) }
    var seen: [(at: UInt64, position: Double, speed: Double)] = []
    try player.play()
    try await Task.sleep(for: .seconds(0.3))
    player.pause()
    try await Task.sleep(for: .seconds(0.4))
    try player.play()
    for speed in [1.0, 0.5, 1.5, 0.25, 1.0] {
      player.setRate(speed)
      for _ in 0..<300 {
        try await Task.sleep(for: .milliseconds(7))
        seen.append((mach_absolute_time(), player.position, speed))
      }
    }
    player.pause()
    #expect(zip(seen, seen.dropFirst()).allSatisfy { $0.position <= $1.position })

    var errors: [Double] = []
    var last = 0.0
    for (time, samples) in heard.all {
      guard let peak = samples.indices.max(by: { abs(samples[$0]) < abs(samples[$1]) }),
        abs(samples[peak]) > 0.3
      else { continue }
      let host = time.hostTime + AVAudioTime.hostTime(forSeconds: Double(peak) / time.sampleRate)
      let second = AVAudioTime.seconds(forHostTime: host)
      guard second - last > 0.15, let near = seen.last(where: { $0.at <= host }) else { continue }
      last = second
      let since = AVAudioTime.seconds(forHostTime: host - near.at)
      let said = near.position + since * near.speed
      errors.append(said - clicks.min { abs($0 - said) < abs($1 - said) }!)
    }
    print("Said too early by, in ms:", errors.map { Int($0 * 1000) })
    // One click may fall into the moment in which the speed changes.
    #expect(errors.count > 8 && errors.filter { abs($0) > 0.03 }.count <= 1)
  }
}
