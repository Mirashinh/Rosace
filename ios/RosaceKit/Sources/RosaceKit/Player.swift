import AVFoundation

/// Plays one recording, or the instruments of one, at any speed and in a loop.
///
/// All files go through one mixer and then one time-pitch unit, and their players start at one
/// moment, so instruments cannot drift apart. The position comes from the samples that the first
/// player has handed on.
@MainActor
public final class Player {
  public struct Source: Sendable {
    public var id: String
    public var file: URL
    public var gain: Float

    public init(id: String, file: URL, gain: Float = 1) {
      (self.id, self.file, self.gain) = (id, file, gain)
    }
  }

  private struct Voice {
    let node = AVAudioPlayerNode()
    let file: AVAudioFile
  }

  public private(set) var isPlaying = false
  public private(set) var loop: LoopRange?
  public private(set) var rate = 1.0
  /// Playing began, stopped, or went back to the start of the loop.
  public var onChange: (() -> Void)?

  private var engine = AVAudioEngine()
  private var mixer = AVAudioMixerNode()
  private var stretch = AVAudioUnitTimePitch()
  private var sources: [Source] = []
  private var voices: [String: Voice] = [:]
  private var first: Voice?
  private var length = 0
  private var sampleRate = 44_100.0

  private var plan = PlaybackPlan(start: 0, length: 0)
  private var scheduled = 0  // passages handed to the players
  private var finished = 0  // passages they are done with
  /// Every change starts a new take. Messages from an earlier one are ignored.
  private var take = 0
  private var resting = 0  // where the music waits while it is paused, in frames
  private var lastSeen: (frames: Double, at: UInt64)?
  private let offline: Bool

  private static let ahead = 4.0  // seconds of loop that are always scheduled

  /// `offline`: a test asks for the sound itself, and nothing reaches the loudspeaker.
  init(offline: AVAudioFormat?) throws {
    self.offline = offline != nil
    if let offline {
      try engine.enableManualRenderingMode(.offline, format: offline, maximumFrameCount: 4096)
    }
    engine.attach(mixer)
    engine.attach(stretch)
  }

  public convenience init() {
    try! self.init(offline: nil)  // can only fail offline
  }

  public var duration: Double { Double(length) / sampleRate }
  public var isLoaded: Bool { first != nil }

  /// Takes over from what was loaded before, at the same place in the music.
  public func load(_ sources: [Source]) throws {
    let opened = try sources.map { ($0, Voice(file: try AVAudioFile(forReading: $0.file))) }
    guard let sound = opened.first?.1.file.processingFormat else { return }
    let wasPlaying = isPlaying
    let at = position
    halt()
    engine.stop()
    voices.values.forEach { engine.detach($0.node) }

    self.sources = sources
    sampleRate = sound.sampleRate
    let stereo = AVAudioFormat(standardFormatWithSampleRate: sampleRate, channels: 2)
    for (source, voice) in opened {
      engine.attach(voice.node)
      engine.connect(voice.node, to: mixer, format: voice.file.processingFormat)
      voice.node.volume = source.gain
    }
    engine.connect(mixer, to: stretch, format: stereo)
    engine.connect(stretch, to: engine.mainMixerNode, format: stereo)
    voices = Dictionary(uniqueKeysWithValues: opened.map { ($0.0.id, $0.1) })
    first = opened[0].1
    length = opened.map { Int($0.1.file.length) }.min() ?? 0
    resting = min(frames(at), length)
    engine.prepare()
    if wasPlaying { try play() }
  }

  /// Starts with a new engine. iOS asks for that when its sound service had to restart.
  public func rebuild() throws {
    resting = currentFrame
    halt()
    (engine, mixer, stretch) = (AVAudioEngine(), AVAudioMixerNode(), AVAudioUnitTimePitch())
    engine.attach(mixer)
    engine.attach(stretch)
    stretch.rate = Float(rate)
    voices = [:]
    try load(sources)
    onChange?()
  }

  /// Silence, and nothing left running.
  public func close() {
    pause()
    engine.stop()
  }

  public func setGain(_ id: String, _ gain: Float) {
    if let i = sources.firstIndex(where: { $0.id == id }) { sources[i].gain = gain }
    voices[id]?.node.volume = gain
  }

  // MARK: Moving through the song

  public func play() throws {
    guard isLoaded, !isPlaying else { return }
    if resting >= length { resting = frames(loop?.start ?? 0) }
    try begin()
  }

  public func pause() {
    guard isPlaying else { return }
    resting = currentFrame
    halt()
    engine.pause()
    onChange?()
  }

  public func seek(_ time: Double) throws {
    let target = min(max(frames(time), 0), length)
    // Jumping past the loop means leaving it; before it is a run-up into it.
    if let loop, target >= frames(loop.end) { self.loop = nil }
    try move(to: target)
  }

  public func setLoop(_ loop: LoopRange?) throws {
    let target = currentFrame
    self.loop = loop
    try move(to: target)
  }

  /// The pitch stays the same.
  public func setRate(_ rate: Double) {
    _ = currentFrame  // remember how far it came at the old speed
    self.rate = Speed.allowed(rate)
    stretch.rate = Float(self.rate)
    onChange?()
  }

  private func move(to target: Int) throws {
    resting = target
    guard isPlaying else {
      onChange?()
      return
    }
    halt()
    if target < length { try begin() } else { onChange?() }
  }

  /// Builds the sound again after the system took the output away, for example with headphones.
  public func recover() throws {
    let wasPlaying = isPlaying
    resting = currentFrame
    halt()
    engine.prepare()
    if wasPlaying { try begin() }
  }

  // MARK: Scheduling

  private func begin() throws {
    plan = PlaybackPlan(
      start: resting, length: length, loop: loop.map { frames($0.start)..<frames($0.end) })
    (scheduled, finished) = (0, 0)
    lastSeen = nil
    take += 1
    fill()
    do { try startTogether() } catch {
      halt()
      throw error
    }
    isPlaying = true
    onChange?()
  }

  /// Starts every player on the same sample. A common clock time is not enough: the players round it
  /// differently, as a test with instruments that should cancel out showed. So we name the sample,
  /// a little ahead of what the engine has already prepared.
  private func startTogether() throws {
    let nodes = voices.values.map(\.node)
    if offline {
      try engine.start()
      nodes.forEach { $0.play() }
      return
    }
    #if os(iOS)
      try AVAudioSession.sharedInstance().setActive(true)
    #endif
    if !engine.isRunning {
      let asked = mach_absolute_time()
      try engine.start()
      // Its samples went on counting during the pause, and until its first new piece of sound it
      // still names an old one. A start in the past would put the position ahead of the sound.
      let patience = Date.now.addingTimeInterval(0.5)
      while (first?.node.lastRenderTime?.hostTime ?? 0) < asked, Date.now < patience {
        usleep(1000)
      }
    }
    let reached = nodes.compactMap { $0.lastRenderTime?.sampleTime }.max() ?? 0
    let clock = first?.node.lastRenderTime?.sampleRate ?? sampleRate
    let start = AVAudioTime(sampleTime: reached + Int64(Self.margin(rate) * clock), atRate: clock)
    nodes.forEach { $0.play(at: start) }
  }

  /// Seconds between "play" and the first sound. With a locked screen, iOS asks for larger pieces.
  private static func margin(_ rate: Double) -> Double {
    #if os(iOS)
      max(0.08, 2.5 * AVAudioSession.sharedInstance().ioBufferDuration * max(rate, 1))
    #else
      0.08
    #endif
  }

  private func halt() {
    take += 1
    isPlaying = false
    voices.values.forEach { $0.node.stop() }
  }

  /// Hands the players the next passages, the same ones to each, without a gap between them.
  private func fill() {
    // One passage without a loop. Short loops need several to stay ahead of the music.
    let enough = plan.loop.map { max(3, Int(Self.ahead * sampleRate) / $0.count + 1) } ?? 1
    while scheduled - finished < enough, let run = plan.run(scheduled) {
      for voice in voices.values {
        let start = AVAudioFramePosition(run.lowerBound)
        let count = AVAudioFrameCount(run.count)
        guard voice.node === first?.node else {
          voice.node.scheduleSegment(voice.file, startingFrame: start, frameCount: count, at: nil)
          continue
        }
        // One player reports for all of them.
        let (take, loops) = (take, plan.loop != nil)
        voice.node.scheduleSegment(
          voice.file, startingFrame: start, frameCount: count, at: nil,
          completionCallbackType: loops ? .dataConsumed : offline ? .dataRendered : .dataPlayedBack
        ) { @Sendable [weak self] _ in
          Task { @MainActor in self?.passageEnded(take: take) }
        }
      }
      scheduled += 1
    }
  }

  private func passageEnded(take: Int) {
    guard take == self.take else { return }
    finished += 1
    if plan.loop != nil {
      fill()
    } else {
      halt()
      engine.pause()
      resting = length
    }
    onChange?()
  }

  // MARK: Position

  /// Seconds in the recording, as heard now.
  public var position: Double { Double(currentFrame) / sampleRate }

  private func frames(_ time: Double) -> Int { Int((time * sampleRate).rounded()) }

  private var currentFrame: Int {
    isPlaying ? plan.position(after: Int(framesHeard())) : resting
  }

  /// How many frames of the plan have reached the ear. Measured on a Mac: within 10 ms at any speed.
  private func framesHeard() -> Double {
    let now = mach_absolute_time()
    let perSecond = rate * sampleRate
    // Without news from the player, for example while headphones are unplugged, time goes on.
    var heard = lastSeen.map {
      $0.frames + (offline ? 0 : seconds(from: $0.at, to: now) * perSecond)
    }
    if let node = first?.node, let rendered = node.lastRenderTime,
      let played = node.playerTime(forNodeTime: rendered)
    {
      // This sample leaves the player for `hostTime`, usually some milliseconds from now. Then the
      // time-pitch unit keeps it for a while, and the output too: long for Bluetooth headphones.
      let sample = Double(played.sampleTime) / played.sampleRate * sampleRate
      let early =
        rendered.isHostTimeValid
        ? seconds(from: now, to: rendered.hostTime) + stretch.latency
          + engine.outputNode.presentationLatency : 0
      heard = sample - early * perSecond
    }
    let frames = max(heard ?? 0, lastSeen?.frames ?? 0, 0)  // never backwards
    lastSeen = (frames, now)
    return frames
  }

  private func seconds(from a: UInt64, to b: UInt64) -> Double {
    b >= a ? AVAudioTime.seconds(forHostTime: b - a) : -AVAudioTime.seconds(forHostTime: a - b)
  }

  // MARK: For tests

  /// Frames that the first player has handed on, which is a little more than was heard.
  var framesTaken: Int {
    guard let node = first?.node, let rendered = node.lastRenderTime else { return 0 }
    return Int(node.playerTime(forNodeTime: rendered)?.sampleTime ?? 0)
  }

  /// The next piece of sound, as it would reach the loudspeaker.
  func render(_ frames: AVAudioFrameCount) throws -> AVAudioPCMBuffer {
    let format = engine.manualRenderingFormat
    let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames)!
    _ = try engine.renderOffline(frames, to: buffer)
    return buffer
  }

  /// Hears the instruments together, or what comes out after the speed was changed. The
  /// loudspeaker stays silent.
  func listen(
    afterStretch: Bool = false, _ hear: @escaping @Sendable (AVAudioPCMBuffer, AVAudioTime) -> Void
  ) {
    let node: AVAudioNode = afterStretch ? stretch : mixer
    node.installTap(onBus: 0, bufferSize: 4096, format: nil) { @Sendable in hear($0, $1) }
    engine.mainMixerNode.outputVolume = 0
  }
}
