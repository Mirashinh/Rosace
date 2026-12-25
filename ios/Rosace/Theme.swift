import SwiftUI

/// The colours of the Mac's interface (frontend/src/styles/index.css). One accent, rose, always
/// means "now" or "do this".
extension Color {
  static let canvas = Color(light: 0xFDF9FA, dark: 0x171013)
  static let card = Color(light: 0xFFFFFF, dark: 0x241A1F)
  static let raised = Color(light: 0xF3E9EC, dark: 0x2F2228)
  static let line = Color(light: 0xEADDE1, dark: 0x38282F)
  static let ink = Color(light: 0x23151A, dark: 0xF8EFF1)
  static let muted = Color(light: 0x6D565E, dark: 0xC0ABB2)
  static let faint = Color(light: 0x85707A, dark: 0x9A848C)
  static let rose = Color(light: 0xC41B4B, dark: 0xFF6F91)
  static let roseFill = Color(light: 0xCD1F51, dark: 0xD42E5B)
  static let roseSoft = Color(light: 0xFCE4EA, dark: 0x4D1C2B)
  static let roseMist = Color(light: 0xFDF0F3, dark: 0x2B1A20)
  static let wave = Color(light: 0xDCB9C3, dark: 0x6D4A55)
  static let alert = Color(light: 0xB3261E, dark: 0xFF9D8A)

  init(light: UInt32, dark: UInt32) {
    func color(_ hex: UInt32) -> UIColor {
      UIColor(
        red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255,
        blue: CGFloat(hex & 255) / 255, alpha: 1)
    }
    let (light, dark) = (color(light), color(dark))
    // iOS may ask from any thread.
    self.init(
      uiColor: UIColor { @Sendable in $0.userInterfaceStyle == .dark ? dark : light })
  }
}

/// The one thing to do on a screen.
struct PrimaryButton: ButtonStyle {
  @Environment(\.isEnabled) private var isEnabled

  func makeBody(configuration: Configuration) -> some View {
    configuration.label
      .font(.headline)
      .foregroundStyle(.white)
      .frame(maxWidth: .infinity, minHeight: 50)
      .background(Color.roseFill, in: .capsule)
      .opacity(isEnabled ? (configuration.isPressed ? 0.8 : 1) : 0.4)
  }
}

/// A round button without a frame, large enough for a thumb.
struct ControlButton: ButtonStyle {
  var isOn = false
  @Environment(\.isEnabled) private var isEnabled

  func makeBody(configuration: Configuration) -> some View {
    configuration.label
      .font(.system(size: 20, weight: .semibold))
      .foregroundStyle(isOn ? Color.rose : Color.ink)
      .frame(width: 52, height: 52)
      .background(isOn ? Color.roseSoft : .clear, in: .circle)
      .contentShape(.circle)
      .opacity(isEnabled ? (configuration.isPressed ? 0.5 : 1) : 0.3)
  }
}
