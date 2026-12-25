import Foundation
import Observation

/// Who is heard. The same three choices as on the Mac.
public enum Mix: String, CaseIterable, Sendable {
  case everyone, guitar, noGuitar

  func gain(_ stem: Stem) -> Float {
    switch self {
    case .everyone: 1
    case .guitar: stem == .guitar ? 1 : 0
    case .noGuitar: stem == .guitar ? 0 : 1
    }
  }
}

/// One open song: its chords, the sound, and where the music is. Screens only draw what is here,
/// and everything that moves follows one position: the one the player reports.
@MainActor
@Observable
public final class SongSession {
  public enum Stage: Equatable, Sendable {
    case loading
    /// The Mac has not found the chords yet.
    case withoutChords
    case failed(String)
    case ready
  }

  public private(set) var song: Song
  public private(set) var stage = Stage.loading
  public private(set) var measures: [Measure] = []
  public private(set) var chords: [ChordEvent] = []
  public private(set) var bars: [Bar] = []
  /// How loud the song is from its start to its end, in 600 steps from 0 to 1.
  public private(set) var outline: [Double] = []
  public private(set) var beatsPerMeasure: Int?
  public private(set) var bpm: Double?
  public private(set) var stems: StemAnalysis?

  /// Whether the sound is here and can be played.
  public private(set) var canPlay = false
  /// What went wrong with the sound, while the chords can be read all the same.
  public private(set) var soundProblem: String?
  public private(set) var isPlaying = false
  public private(set) var position = 0.0
  public private(set) var nowIndex: Int?
  public private(set) var barIndex: Int?
  public private(set) var rate = 1.0
  public private(set) var loop: LoopRange?
  public private(set) var isLooping = false
  public private(set) var mix = Mix.everyone
  /// The mix somebody asked for while its instruments are still being loaded.
  public private(set) var wantedMix: Mix?

  @ObservationIgnored public let library: Library
  @ObservationIgnored private let player: Player
  @ObservationIgnored private let settings: UserDefaults
  @ObservationIgnored private var content: SongContent?
  @ObservationIgnored private var scrubbing: Double?
  @ObservationIgnored private var playsStems = false
  @ObservationIgnored private var mixing: Task<Void, Never>?
  /// Called when something changes that the lock screen shows.
  @ObservationIgnored public var onChange: (() -> Void)?

  public init(
    song: Song, library: Library, player: Player = Player(), settings: UserDefaults = .standard
  ) {
    (self.song, self.library, self.player, self.settings) = (song, library, player, settings)
    level = settings.string(forKey: "level").flatMap(ChordLevel.init) ?? .simple
    capo = settings.object(forKey: "capo.\(song.id)") as? Int ?? song.capo
    player.onChange = { [weak self] in
      self?.follow()
      self?.onChange?()
    }
  }

  // MARK: Choices

  public var level: ChordLevel {
    didSet {
      settings.set(level.rawValue, forKey: "level")
      if level != oldValue { arrange() }
    }
  }

  /// Starts as on the Mac. Changing it here changes only this iPhone.
  public private(set) var capo: Int

  public func setCapo(_ fret: Int) {
    capo = min(max(fret, 0), highestCapo)
    settings.set(capo, forKey: "capo.\(song.id)")
  }

  public func shape(for chord: ChordEvent?) -> ChordShape? {
    chord.flatMap { RosaceKit.shape(for: $0, tuning: song.tuning, capo: capo) }
  }

  public var now: ChordEvent? { nowIndex.map { chords[$0] } }

  /// The next chord that is another one, to get the hand ready.
  public var next: ChordEvent? {
    let from = nowIndex.map { $0 + 1 } ?? 0
    return chords[min(from, chords.count)...].first { $0.root != nil && $0.label != now?.label }
  }

  public var duration: Double { player.isLoaded ? player.duration : song.duration }

  // MARK: Opening

  /// What is on the iPhone appears at once; then the Mac is asked for anything newer.
  public func open() async {
    if stage != .ready { stage = .loading }
    if let known = library.store.content(of: song.id) { show(known) }
    loadPlayer()
    do {
      if let fresh = try await library.loadChords(of: song) {
        show(fresh)
      } else if content == nil {
        stage = .withoutChords
        return
      }
    } catch is CancellationError {
      return
    } catch {
      if content == nil {
        stage = .failed(error.localizedDescription)
        return
      }
    }
    await loadSound()
  }

  public func loadSound() async {
    guard !canPlay else { return }
    soundProblem = nil
    do {
      try await library.loadSound(of: song.id)
      loadPlayer()
      if !canPlay { soundProblem = "This recording could not be opened." }
    } catch is CancellationError {
    } catch {
      soundProblem = error.localizedDescription
    }
  }

  private func loadPlayer() {
    guard !canPlay, library.hasSound(song.id) else { return }
    do {
      try player.load([.init(id: "song", file: library.soundFile(song.id))])
      canPlay = true
      follow()
    } catch {
      // Damaged on the way: the next attempt loads it again.
      library.removeFromPhone(song.id)
    }
  }

  /// Leaves the song: the sound stops, and downloads that nobody waits for any more too.
  public func close() {
    mixing?.cancel()
    player.close()
    onChange = nil
  }

  private func show(_ content: SongContent) {
    self.content = content
    song = content.song
    if settings.object(forKey: "capo.\(song.id)") == nil { capo = song.capo }
    (measures, stems) = (content.beats.measures, content.stems)
    outline = waveform(content.peaks, lines: 600)
    (beatsPerMeasure, bpm) = (content.beats.beatsPerMeasure, content.beats.tempo.bpm)
    arrange()
    stage = .ready
  }

  private func arrange() {
    guard let content else { return }
    let beats = content.beats.beats
    chords = content.chords[level] ?? []
    let rests = findRests(beats, end: song.duration, peaks: content.peaks)
    bars = layOutBars(content.beats.measures, chords: chords, beats: beats, silent: rests)
    follow()
  }

  // MARK: The one clock

  /// Reads the position once and moves everything there. The screen calls it for every frame.
  public func follow() {
    let playing = player.isPlaying
    if isPlaying != playing { isPlaying = playing }
    if isLooping, player.loop == nil { isLooping = false }
    let place = scrubbing ?? player.position
    if position != place { position = place }
    let now = index(in: chords, at: place, start: \.start)
    if nowIndex != now { nowIndex = now }
    let bar = index(in: measures, at: place, start: \.start)
    if barIndex != bar { barIndex = bar }
  }

  private func attempt(_ work: () throws -> Void) {
    do { try work() } catch { soundProblem = "The sound could not start. Try again." }
    follow()
  }

  // MARK: Playing

  public func play() { attempt { try player.play() } }
  public func pause() { attempt { player.pause() } }
  public func togglePlay() { isPlaying ? pause() : play() }

  public func seek(_ time: Double) {
    scrubbing = nil
    attempt { try player.seek(time) }
  }

  /// While a finger is on the waveform: shows the place, and goes there when it lifts.
  public func scrub(_ time: Double) {
    scrubbing = min(max(time, 0), duration)
    follow()
  }

  public func endScrub() {
    if let scrubbing { seek(scrubbing) }
  }

  public func nextBar() { seek(nextPosition(player.position, measures, duration: duration)) }

  public func previousBar() {
    seek(previousPosition(player.position, measures, rate: rate))
  }

  public func setRate(_ value: Double) {
    let allowed = Speed.allowed(value)
    guard allowed != rate else { return }
    rate = allowed
    attempt { player.setRate(allowed) }
  }

  /// Builds the sound again after the system took it away.
  public func recover() { attempt { try player.recover() } }
  public func rebuild() { attempt { try player.rebuild() } }

  // MARK: Loop

  /// Loops from the start of one bar to the end of another, and goes there.
  public func loopBars(_ a: Int, _ b: Int) {
    let (first, last) = (min(a, b), max(a, b))
    guard measures.indices.contains(first), measures.indices.contains(last) else { return }
    let range = LoopRange(measures[first].start, measures[last].end, duration: duration)
    setLoop(range)
    seek(measures[first].start)
  }

  public func setLoop(_ range: LoopRange?) {
    loop = range
    isLooping = range != nil
    attempt { try player.setLoop(range) }
  }

  /// Off and on again, or this bar if nothing was chosen yet.
  public func toggleLoop() {
    if let loop {
      isLooping.toggle()
      let range = isLooping ? loop : nil
      attempt {
        try player.setLoop(range)
        // Behind it there is nothing to repeat, so go back into it.
        if range != nil, player.position >= loop.end { try player.seek(loop.start) }
      }
    } else if let barIndex {
      setLoop(LoopRange(measures[barIndex].start, measures[barIndex].end, duration: duration))
    } else {
      setLoop(LoopRange(position, position + 4, duration: duration))
    }
  }

  /// The numbers of the first and last bar of the loop, to name it.
  public var loopedBars: (first: Int, last: Int)? {
    guard let loop else { return nil }
    let inside = measures.filter(loop.holds)
    guard let first = inside.first, let last = inside.last else { return nil }
    return (first.number, last.number)
  }

  // MARK: Instruments

  /// Hear everyone, the guitar alone, or everyone else. Loads the instruments the first time.
  public func hear(_ mix: Mix) {
    guard let stems, mix != (wantedMix ?? self.mix) else { return }
    mixing?.cancel()
    if mix == .everyone && !playsStems {
      (wantedMix, self.mix) = (nil, mix)
      return
    }
    wantedMix = mix
    soundProblem = nil
    mixing = Task {
      do {
        try await library.loadStems(stems, of: song.id)
        try Task.checkCancellation()
        try play(mix, of: stems)
      } catch is CancellationError {
        return
      } catch {
        soundProblem = error.localizedDescription
      }
      wantedMix = nil
    }
  }

  private func play(_ mix: Mix, of stems: StemAnalysis) throws {
    if playsStems {
      stems.stems.forEach { player.setGain($0.rawValue, mix.gain($0)) }
    } else {
      try player.load(
        stems.stems.map {
          .init(id: $0.rawValue, file: library.stemFile($0, song.id), gain: mix.gain($0))
        })
      playsStems = true
    }
    self.mix = mix
    follow()
  }
}
