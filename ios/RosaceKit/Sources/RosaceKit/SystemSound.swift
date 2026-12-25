#if os(iOS)
  import AVFoundation
  import MediaPlayer

  /// Everything about sound that iOS wants to know or decide: playing with a locked screen, calls,
  /// headphones, and the controls on the lock screen.
  @MainActor
  public final class SystemSound {
    private let session: SongSession
    private var listening: [Task<Void, Never>] = []
    private var commands: [(MPRemoteCommand, Any)] = []
    private var interrupted = false
    private let artwork: MPMediaItemArtwork?

    public init(session: SongSession, artwork: UIImage?) {
      self.session = session
      // iOS asks for the picture on a thread of its own.
      self.artwork = artwork.map { image in
        MPMediaItemArtwork(boundsSize: image.size) { @Sendable _ in image }
      }
      session.onChange = { [weak self] in self?.changed() }
      try? AVAudioSession.sharedInstance().setCategory(.playback)
      listen()
      addCommands()
    }

    public func close() {
      listening.forEach { $0.cancel() }
      commands.forEach { $0.removeTarget($1) }
      (listening, commands) = ([], [])
      MPNowPlayingInfoCenter.default().nowPlayingInfo = nil
      try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    // MARK: Calls, headphones and other apps

    private func on<Value: Sendable>(
      _ name: Notification.Name, _ read: @escaping @Sendable (Notification) -> Value,
      _ act: @escaping @MainActor (SystemSound, Value) -> Void
    ) {
      listening.append(
        Task { [weak self] in
          for await value in NotificationCenter.default.notifications(named: name).map(read) {
            guard let self else { return }
            act(self, value)
          }
        })
    }

    private func listen() {
      on(AVAudioSession.interruptionNotification) { note in
        let info = note.userInfo
        let type = info?[AVAudioSessionInterruptionTypeKey] as? UInt ?? 0
        let options = info?[AVAudioSessionInterruptionOptionKey] as? UInt ?? 0
        return (
          began: type == AVAudioSession.InterruptionType.began.rawValue,
          resume: AVAudioSession.InterruptionOptions(rawValue: options).contains(.shouldResume)
        )
      } _: { me, change in
        if change.began {
          me.interrupted = me.session.isPlaying
          me.session.pause()
        } else if me.interrupted, change.resume {
          me.interrupted = false
          me.session.play()
        }
      }
      on(AVAudioSession.routeChangeNotification) { note in
        note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt
      } _: { me, reason in
        // Unplugged headphones: nobody wants the loudspeaker to go on.
        if reason == AVAudioSession.RouteChangeReason.oldDeviceUnavailable.rawValue {
          me.session.pause()
        }
      }
      on(.AVAudioEngineConfigurationChange) { _ in
      } _: { me, _ in
        Task {
          // If headphones were unplugged, the message about that must pause the music first.
          try? await Task.sleep(for: .milliseconds(200))
          me.session.recover()
        }
      }
      on(AVAudioSession.mediaServicesWereResetNotification) { _ in
      } _: { me, _ in
        try? AVAudioSession.sharedInstance().setCategory(.playback)
        me.session.rebuild()
      }
    }

    // MARK: Lock screen

    private func addCommands() {
      let center = MPRemoteCommandCenter.shared()
      func add(_ command: MPRemoteCommand, _ act: @escaping @MainActor (SongSession) -> Void) {
        let target = command.addTarget { @Sendable [weak session] _ in
          Task { @MainActor in session.map(act) }
          return .success
        }
        commands.append((command, target))
      }
      add(center.playCommand) { $0.play() }
      add(center.pauseCommand) { $0.pause() }
      add(center.togglePlayPauseCommand) { $0.togglePlay() }
      add(center.nextTrackCommand) { $0.nextBar() }
      add(center.previousTrackCommand) { $0.previousBar() }
      let seek = center.changePlaybackPositionCommand
      let target = seek.addTarget { @Sendable [weak session] event in
        guard let time = (event as? MPChangePlaybackPositionCommandEvent)?.positionTime else {
          return .commandFailed
        }
        Task { @MainActor in session?.seek(time) }
        return .success
      }
      commands.append((seek, target))
    }

    private func changed() {
      var info: [String: Any] = [
        MPMediaItemPropertyTitle: session.song.title,
        MPMediaItemPropertyPlaybackDuration: session.duration,
        MPNowPlayingInfoPropertyElapsedPlaybackTime: session.position,
        MPNowPlayingInfoPropertyPlaybackRate: session.isPlaying ? session.rate : 0,
        MPNowPlayingInfoPropertyDefaultPlaybackRate: 1.0,
      ]
      if let artist = session.song.artist { info[MPMediaItemPropertyArtist] = artist }
      if let artwork { info[MPMediaItemPropertyArtwork] = artwork }
      MPNowPlayingInfoCenter.default().nowPlayingInfo = info
    }
  }
#endif
