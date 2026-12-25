import Foundation

/// What can go wrong between the phone and the Mac, in words that say what to do.
public enum MacError: LocalizedError, Equatable {
  case notReachable
  case notConnected
  case codeRefused
  case gone
  case unexpected(Int)

  public var errorDescription: String? {
    switch self {
    case .notReachable:
      "Your Mac can’t be reached. Check that Rosace is open there with iPhone access turned on, "
        + "and that both are on the same Wi-Fi."
    case .notConnected: "Your Mac no longer knows this iPhone. Connect it again."
    case .codeRefused: "This code does not work. Make a new one on your Mac."
    case .gone: "This is no longer on your Mac."
    case .unexpected(let status):
      "Your Mac answered in a way Rosace does not understand (\(status))."
    }
  }
}

/// Asks the Mac for songs. It can only read: the Mac offers nothing else.
public actor MacClient {
  public struct Paired: Codable, Sendable {
    public var token: String
    /// What the Mac is called.
    public var mac: String
  }

  private let address: MacAddress
  private let token: String?
  private let session: URLSession
  /// The address that answered last, so that the others are not tried every time.
  private var working: URL?

  public init(address: MacAddress, token: String? = nil) {
    self.address = address
    self.token = token
    let settings = URLSessionConfiguration.ephemeral  // no cookies, and nothing kept on disk
    settings.timeoutIntervalForRequest = 8
    settings.urlCache = nil
    settings.allowsCellularAccess = false
    session = URLSession(configuration: settings, delegate: NoRedirects(), delegateQueue: nil)
  }

  deinit { session.invalidateAndCancel() }

  // MARK: Questions

  public func pair(code: String, name: String) async throws -> Paired {
    let body = try JSONEncoder().encode(["code": code, "name": String(name.prefix(60))])
    do {
      return try JSONDecoder.mac.decode(Paired.self, from: await send("api/pair", body: body))
    } catch MacError.unexpected(403) {
      throw MacError.codeRefused
    }
  }

  /// The answers are kept as they came, so that the same bytes can be saved and read again.
  public func songs() async throws -> Data { try await send("api/songs") }

  public func read(_ item: SongItem, of song: String) async throws -> Data {
    try await send(item.path(song))
  }

  /// Loads sound to a file, telling how far it is from 0 to 1.
  public func download(
    _ item: SongItem, of song: String, to target: URL,
    progress: @escaping @Sendable (Double) -> Void
  ) async throws {
    try await trying { base in
      let request = self.request(item.path(song), at: base)
      let transfer = Transfer()
      let status = try await withTaskCancellationHandler {
        try await withCheckedThrowingContinuation { continuation in
          let task = self.session.downloadTask(with: request) { file, response, error in
            continuation.resume(
              with: Result {
                guard let file, let response = response as? HTTPURLResponse else {
                  throw error ?? URLError(.badServerResponse)
                }
                if response.statusCode == 200 {
                  // The file only exists until this block ends.
                  try? FileManager.default.removeItem(at: target)
                  try FileManager.default.moveItem(at: file, to: target)
                }
                return response.statusCode
              })
          }
          transfer.start(task, progress: progress)
        }
      } onCancel: {
        transfer.cancel()
      }
      try Self.check(status)
    }
  }

  // MARK: Sending

  private func request(_ path: String, at base: URL, body: Data? = nil) -> URLRequest {
    var request = URLRequest(url: URL(string: path, relativeTo: base)!)
    if let token { request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
    if let body {
      request.httpMethod = "POST"
      request.httpBody = body
      request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    }
    return request
  }

  private func send(_ path: String, body: Data? = nil) async throws -> Data {
    try await trying { base in
      let (data, response) = try await self.session.data(
        for: self.request(path, at: base, body: body))
      try Self.check((response as? HTTPURLResponse)?.statusCode ?? 0)
      return data
    }
  }

  private static func check(_ status: Int) throws {
    switch status {
    case 200: return
    case 401: throw MacError.notConnected
    case 404: throw MacError.gone
    default: throw MacError.unexpected(status)
    }
  }

  /// Uses the address that worked last, or finds one that does.
  private func trying<T: Sendable>(_ work: (URL) async throws -> T) async throws -> T {
    let bases = working.map { [$0] + address.urls.filter { $0 != working } } ?? address.urls
    for base in bases {
      do {
        let answer = try await work(base)
        working = base
        return answer
      } catch let error as URLError {
        if error.code == .cancelled { throw CancellationError() }
        // Somebody else may live at this address by now: try the next one.
      }
    }
    working = nil
    throw MacError.notReachable
  }
}

/// A Mac never sends the phone elsewhere. Following would carry the token to a stranger.
private final class NoRedirects: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest
  ) async -> URLRequest? { nil }
}

/// A download that can be watched and stopped from anywhere.
private final class Transfer: @unchecked Sendable {
  private let lock = NSLock()
  private var task: URLSessionTask?
  private var watching: NSKeyValueObservation?
  private var stopped = false

  func start(_ task: URLSessionTask, progress: @escaping @Sendable (Double) -> Void) {
    lock.withLock {
      self.task = task
      watching = task.progress.observe(\.fractionCompleted) { value, _ in
        progress(value.fractionCompleted)
      }
      if stopped { task.cancel() }
    }
    task.resume()
  }

  func cancel() {
    lock.withLock {
      stopped = true
      task?.cancel()
    }
  }
}
