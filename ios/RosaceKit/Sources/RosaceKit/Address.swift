import Foundation

/// Where Rosace runs. Only addresses inside a home network are accepted, so that neither a wrong
/// QR code nor a typing mistake can send anything to the internet.
public struct MacAddress: Codable, Hashable, Sendable {
  public static let usualPort = 8322

  public var host: String
  public var port: Int
  /// The Mac's name in the home network. It still finds the Mac after the router gave it a new
  /// address.
  public var name: String?

  public init?(host: String, port: Int = usualPort, name: String? = nil) {
    let host = host.trimmingCharacters(in: .whitespaces).lowercased()
    guard Self.isPrivate(host) || Self.isLocalName(host), (1...65_535).contains(port) else {
      return nil
    }
    (self.host, self.port) = (host, port)
    self.name = name.map { $0.lowercased() }.flatMap { Self.isLocalName($0) ? $0 : nil }
  }

  /// "192.168.1.20" or "192.168.1.20:8322", as somebody types it.
  public init?(typed text: String) {
    let parts = text.trimmingCharacters(in: .whitespacesAndNewlines).split(
      separator: ":", omittingEmptySubsequences: false)
    guard let host = parts.first, parts.count <= 2 else { return nil }
    let port = parts.count == 2 ? Int(parts[1]) : Self.usualPort
    guard let port else { return nil }
    self.init(host: String(host), port: port)
  }

  /// First the address, then the name.
  var urls: [URL] {
    ([host] + (name.map { [$0] } ?? [])).compactMap { URL(string: "http://\($0):\(port)") }
  }

  static func isPrivate(_ host: String) -> Bool {
    let parts = host.split(separator: ".", omittingEmptySubsequences: false)
    let bytes = parts.compactMap { $0.count <= 3 && $0.allSatisfy(\.isASCII) ? UInt8($0) : nil }
    guard parts.count == 4, bytes.count == 4 else { return false }
    return bytes[0] == 10 || (bytes[0] == 172 && (16...31).contains(bytes[1]))
      || (bytes[0] == 192 && bytes[1] == 168)
  }

  static func isLocalName(_ host: String) -> Bool {
    let label = host.hasSuffix(".local") ? host.dropLast(6) : ""
    return !label.isEmpty && label.count <= 63
      && label.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-") }
  }
}

/// What the QR code in the Mac's Settings says.
public struct PairingLink: Hashable, Sendable {
  public var address: MacAddress
  public var code: String

  public init(address: MacAddress, code: String) {
    (self.address, self.code) = (address, code)
  }

  /// Nil for the QR code of anything else.
  public init?(_ text: String) {
    guard let parts = URLComponents(string: text), parts.scheme == "rosace", parts.host == "pair"
    else { return nil }
    func value(_ name: String) -> String? { parts.queryItems?.first { $0.name == name }?.value }
    guard let host = value("host"), let port = value("port").flatMap(Int.init),
      let address = MacAddress(host: host, port: port, name: value("name")),
      let code = value("code").flatMap(Self.digits)
    else { return nil }
    (self.address, self.code) = (address, code)
  }

  /// The eight digits of a code, however they were spaced. Nil if it is not one.
  public static func digits(_ text: String) -> String? {
    let digits = text.filter { !$0.isWhitespace && $0 != "-" }
    return digits.count == 8 && digits.allSatisfy { $0.isASCII && $0.isNumber } ? digits : nil
  }
}
