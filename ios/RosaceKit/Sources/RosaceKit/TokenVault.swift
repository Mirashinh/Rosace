import Foundation
import Security

/// Keeps the one secret of the app. Tests use a vault in memory.
public protocol TokenVault: Sendable {
  func read() -> String?
  func save(_ token: String) throws
  func remove()
}

/// The Keychain of this device only: not in backups, not in iCloud.
public struct KeychainVault: TokenVault {
  public init() {}

  private var place: [CFString: Any] {
    [
      kSecClass: kSecClassGenericPassword,
      kSecAttrService: "app.rosace.ios",
      kSecAttrAccount: "mac-token",
      kSecUseDataProtectionKeychain: true,
    ]
  }

  public func read() -> String? {
    var found: CFTypeRef?
    let query = place.merging([kSecReturnData: true]) { $1 }
    guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess else { return nil }
    return (found as? Data).flatMap { String(data: $0, encoding: .utf8) }
  }

  public func save(_ token: String) throws {
    remove()
    let item = place.merging([
      kSecValueData: Data(token.utf8),
      // Readable while the screen is locked, because music may still be loading then.
      kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
    ]) { $1 }
    let status = SecItemAdd(item as CFDictionary, nil)
    guard status == errSecSuccess else {
      throw NSError(
        domain: NSOSStatusErrorDomain, code: Int(status),
        userInfo: [NSLocalizedDescriptionKey: "The connection could not be saved in the Keychain."])
    }
  }

  public func remove() { SecItemDelete(place as CFDictionary) }
}
