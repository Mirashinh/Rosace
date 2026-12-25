import AVFoundation

@testable import RosaceKit

/// Sounds whose content says exactly where in the recording they come from.
enum Signals {
  static let rate = 44_100.0

  static func folder() -> URL {
    let url = FileManager.default.temporaryDirectory.appending(path: "rosace-\(UUID().uuidString)")
    try! FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
  }

  /// A lossless file with one value for each frame.
  static func write(_ samples: [Float], to folder: URL, name: String = "a.flac") -> URL {
    let url = folder.appending(path: name)
    let settings: [String: Any] = [
      AVFormatIDKey: kAudioFormatFLAC, AVSampleRateKey: rate, AVNumberOfChannelsKey: 2,
      AVLinearPCMBitDepthKey: 24, AVEncoderBitDepthHintKey: 24,
    ]
    let file = try! AVAudioFile(forWriting: url, settings: settings)
    let buffer = AVAudioPCMBuffer(
      pcmFormat: file.processingFormat, frameCapacity: AVAudioFrameCount(samples.count))!
    buffer.frameLength = buffer.frameCapacity
    for channel in 0..<2 {
      for (i, value) in samples.enumerated() { buffer.floatChannelData![channel][i] = value }
    }
    try! file.write(from: buffer)
    return url
  }

  /// Rises evenly from -0.8 to 0.8, so a sample tells its own place.
  static func ramp(_ count: Int) -> [Float] {
    (0..<count).map { Float($0) / Float(count) * 1.6 - 0.8 }
  }

  /// Noise that never repeats, for finding a passage again.
  static func noise(_ count: Int, seed: UInt64 = 7) -> [Float] {
    var state = seed
    return (0..<count).map { _ in
      state = state &* 6_364_136_223_846_793_005 &+ 1_442_695_040_888_963_407
      return Float(Int64(bitPattern: state) >> 40) / Float(1 << 23) * 0.4
    }
  }

  static func clicks(at times: [Double], seconds: Double) -> [Float] {
    var samples = [Float](repeating: 0, count: Int(seconds * rate))
    for time in times {
      let start = Int(time * rate)
      for i in 0..<400 where start + i < samples.count {
        samples[start + i] = 0.8 * Float(sin(Double(i) * 0.25) * exp(-Double(i) / 90))
      }
    }
    return samples
  }
}

extension AVAudioPCMBuffer {
  var left: [Float] {
    Array(UnsafeBufferPointer(start: floatChannelData![0], count: Int(frameLength)))
  }
}
