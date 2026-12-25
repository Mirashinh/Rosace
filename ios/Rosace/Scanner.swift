import AVFoundation
import RosaceKit
import SwiftUI

/// The camera, looking for the QR code of a Mac. It ignores every other code.
struct Scanner: View {
  var done: (PairingLink?) -> Void
  @State private var isAllowed: Bool?

  var body: some View {
    ZStack {
      Color.black.ignoresSafeArea()
      if isAllowed == true {
        Camera { done($0) }.ignoresSafeArea()
        RoundedRectangle(cornerRadius: 28).strokeBorder(.white.opacity(0.9), lineWidth: 3)
          .frame(width: 240, height: 240)
          .accessibilityHidden(true)
        Text("Point at the code in Rosace on your Mac")
          .font(.headline)
          .frame(maxHeight: .infinity, alignment: .bottom)
          .padding(.bottom, 60)
      } else if isAllowed == false {
        VStack(spacing: 12) {
          Text("Rosace may not use the camera").font(.headline)
          Text("Allow it in Settings, or go back and type the address and the code.")
            .multilineTextAlignment(.center)
          Button("Open Settings") {
            UIApplication.shared.open(URL(string: UIApplication.openSettingsURLString)!)
          }
          .buttonStyle(PrimaryButton())
          .frame(maxWidth: 220)
        }
        .padding(32)
      }
    }
    .foregroundStyle(.white)
    .overlay(alignment: .topTrailing) {
      Button("Close", systemImage: "xmark") { done(nil) }
        .labelStyle(.iconOnly)
        .font(.title3.weight(.semibold))
        .foregroundStyle(.white)
        .frame(width: 52, height: 52)
        .padding(8)
    }
    .task { isAllowed = await AVCaptureDevice.requestAccess(for: .video) }
  }
}

private struct Camera: UIViewRepresentable {
  var found: (PairingLink) -> Void

  func makeUIView(context: Context) -> CameraView { CameraView(found: found) }
  func updateUIView(_ view: CameraView, context: Context) {}
  static func dismantleUIView(_ view: CameraView, coordinator: ()) { view.stop() }
}

private final class CameraView: UIView, AVCaptureMetadataOutputObjectsDelegate {
  override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }

  /// Starting and stopping the camera takes a moment, so it happens away from the screen.
  private nonisolated struct Session: @unchecked Sendable { let capture = AVCaptureSession() }
  private let session = Session()
  private let queue = DispatchQueue(label: "app.rosace.camera")
  private var found: ((PairingLink) -> Void)?

  init(found: @escaping (PairingLink) -> Void) {
    self.found = found
    super.init(frame: .zero)
    guard let camera = AVCaptureDevice.default(for: .video),
      let input = try? AVCaptureDeviceInput(device: camera), session.capture.canAddInput(input)
    else { return }
    let output = AVCaptureMetadataOutput()
    session.capture.addInput(input)
    session.capture.addOutput(output)
    output.setMetadataObjectsDelegate(self, queue: .main)
    output.metadataObjectTypes = [.qr]
    let preview = layer as! AVCaptureVideoPreviewLayer
    preview.session = session.capture
    preview.videoGravity = .resizeAspectFill
    queue.async { [session] in session.capture.startRunning() }
  }

  required init?(coder: NSCoder) { fatalError("Not made from a file") }

  func stop() {
    found = nil
    queue.async { [session] in session.capture.stopRunning() }
  }

  nonisolated func metadataOutput(
    _ output: AVCaptureMetadataOutput, didOutput objects: [AVMetadataObject],
    from connection: AVCaptureConnection
  ) {
    let texts = objects.compactMap { ($0 as? AVMetadataMachineReadableCodeObject)?.stringValue }
    MainActor.assumeIsolated {  // delivered on the main queue, as asked above
      guard let link = texts.lazy.compactMap(PairingLink.init).first, let found else { return }
      self.found = nil  // once is enough
      UINotificationFeedbackGenerator().notificationOccurred(.success)
      found(link)
    }
  }
}
