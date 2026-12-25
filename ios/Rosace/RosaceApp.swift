import RosaceKit
import SwiftUI

@main
struct RosaceApp: App {
  @State private var library = Library()
  @Environment(\.scenePhase) private var phase

  var body: some Scene {
    WindowGroup {
      #if targetEnvironment(macCatalyst)
        // On a Mac this target only draws pictures of the app, see Screenshots.swift.
        Screenshots()
      #else
        Home(library: library).tint(.rose)
          .onChange(of: phase) { _, phase in
            if phase == .active { Task { await library.refresh() } }
          }
      #endif
    }
  }
}

struct Home: View {
  var library: Library

  var body: some View {
    if library.connection == .none, library.songs.isEmpty {
      ConnectView(library: library)
    } else {
      SongsView(library: library)
    }
  }
}
