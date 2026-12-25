import RosaceKit
import SwiftUI

/// Connecting this iPhone to a Mac: by its QR code, or by typing what is written next to it.
struct ConnectView: View {
  var library: Library
  /// Given when the screen can be left without connecting.
  var close: (() -> Void)?
  @State private var isScanning = false
  @State private var isTyping = false
  @State private var address = ""
  @State private var code = ""
  @State private var isBusy = false
  @State private var problem: String?

  init(library: Library, isTyping: Bool = false, close: (() -> Void)? = nil) {
    (self.library, self.close) = (library, close)
    _isTyping = State(initialValue: isTyping)
  }

  var body: some View {
    ScrollView {
      VStack(spacing: 24) {
        RosaceMark(size: 112, isWaiting: isBusy).padding(.top, 28)
        VStack(spacing: 8) {
          Text("Connect your Mac").font(.system(.largeTitle, design: .serif))
          Text(
            "Your songs and their chords come from Rosace on your Mac, over your own Wi\u{2011}Fi."
          )
          .foregroundStyle(Color.muted)
        }
        .multilineTextAlignment(.center)
        VStack(alignment: .leading, spacing: 14) {
          Step(number: 1, text: "Open Rosace on your Mac.")
          Step(number: 2, text: "Open its Settings, then iPhone, and turn it on.")
          Step(number: 3, text: "Scan the code that appears there.")
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(18)
        .background(Color.card, in: .rect(cornerRadius: 20))
        if let problem {
          Text(problem).font(.subheadline).foregroundStyle(Color.alert)
            .multilineTextAlignment(.center)
        }
        if isTyping { form }
        VStack(spacing: 12) {
          if !isTyping {
            Button("Scan the code") { isScanning = true }.buttonStyle(PrimaryButton())
          }
          Button(isTyping ? "Scan the code instead" : "Type it instead") {
            withAnimation { isTyping.toggle() }
          }
          .font(.subheadline.weight(.medium))
          .frame(minHeight: 44)
        }
      }
      .padding(.horizontal, 24)
      .padding(.bottom, 24)
      .disabled(isBusy)
    }
    .foregroundStyle(Color.ink)
    .background(Color.canvas)
    .scrollDismissesKeyboard(.interactively)
    .overlay(alignment: .topTrailing) {
      if let close {
        Button("Close", systemImage: "xmark", action: close)
          .labelStyle(.iconOnly)
          .buttonStyle(ControlButton())
          .padding(6)
      }
    }
    .fullScreenCover(isPresented: $isScanning) {
      Scanner { link in
        isScanning = false
        if let link { connect(link) }
      }
    }
  }

  private var form: some View {
    VStack(spacing: 10) {
      field("Address, for example 192.168.1.20:8322", text: $address)
        .keyboardType(.numbersAndPunctuation)
      field("Code, 8 digits", text: $code).keyboardType(.numberPad)
      Button("Connect") {
        guard let place = MacAddress(typed: address) else {
          problem = "This is not an address in your home network. Type it as your Mac shows it."
          return
        }
        PairingLink.digits(code).map { connect(PairingLink(address: place, code: $0)) }
      }
      .buttonStyle(PrimaryButton())
      .disabled(address.isEmpty || PairingLink.digits(code) == nil)
      .padding(.top, 4)
    }
  }

  private func field(_ prompt: String, text: Binding<String>) -> some View {
    TextField(prompt, text: text)
      .textInputAutocapitalization(.never)
      .autocorrectionDisabled()
      .monospacedDigit()
      .padding(.horizontal, 16)
      .frame(minHeight: 50)
      .background(Color.raised, in: .rect(cornerRadius: 14))
  }

  private func connect(_ link: PairingLink) {
    (isBusy, problem) = (true, nil)
    Task {
      do {
        try await library.connect(link, deviceName: UIDevice.current.name)
        close?()
      } catch MacError.notReachable {
        problem =
          MacError.notReachable.localizedDescription
          + " If iOS asked about your local network and you said no, allow it in Settings, "
          + "Privacy & Security, Local Network."
      } catch {
        problem = error.localizedDescription
      }
      isBusy = false
    }
  }
}

private struct Step: View {
  var number: Int
  var text: String

  var body: some View {
    HStack(alignment: .firstTextBaseline, spacing: 12) {
      Text("\(number)").font(.headline.monospacedDigit()).foregroundStyle(Color.rose)
      Text(text)
    }
    .accessibilityElement(children: .combine)
  }
}
