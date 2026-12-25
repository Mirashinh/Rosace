import RosaceKit
import SwiftUI

/// Songs of the Mac and of this iPhone in one list.
struct SongsView: View {
  var library: Library
  @State private var search = ""
  @State private var isConnecting = false
  @State private var asksToDisconnect = false

  var body: some View {
    NavigationStack {
      List {
        notice
        ForEach(shown) { song in
          NavigationLink(value: song) {
            SongRow(
              song: song, isSaved: library.saved.contains(song.id),
              isAway: library.connection == .notReachable, progress: library.downloads[song.id])
          }
          .swipeActions {
            if library.saved.contains(song.id) {
              Button("Remove from iPhone", systemImage: "trash", role: .destructive) {
                library.removeFromPhone(song.id)
              }
            }
          }
        }
        .listRowBackground(Color.clear)
        .listRowSeparatorTint(.line)
      }
      .listStyle(.plain)
      .scrollContentBackground(.hidden)
      .background(Color.canvas)
      .overlay { if library.songs.isEmpty { empty } }
      .refreshable { await library.refresh() }
      .searchable(text: $search, prompt: "Songs and artists")
      .navigationTitle("Songs")
      .navigationDestination(for: Song.self) { SongScreen(song: $0, library: library) }
      .toolbar {
        ToolbarItem(placement: .topBarLeading) { RosaceMark(size: 30) }
        ToolbarItem(placement: .topBarTrailing) { menu }
      }
    }
    .task { await library.refresh() }
    .sheet(isPresented: $isConnecting) { ConnectView(library: library) { isConnecting = false } }
    .confirmationDialog(
      "Disconnect from \(library.macName ?? "your Mac")?", isPresented: $asksToDisconnect,
      titleVisibility: .visible
    ) {
      Button("Disconnect", role: .destructive) { library.disconnect() }
    } message: {
      Text("Songs saved on this iPhone stay here.")
    }
  }

  private var shown: [Song] {
    let words = search.trimmingCharacters(in: .whitespaces)
    guard !words.isEmpty else { return library.songs }
    return library.songs.filter {
      $0.title.localizedStandardContains(words)
        || $0.artist?.localizedStandardContains(words) == true
    }
  }

  private var menu: some View {
    Menu("Mac", systemImage: "ellipsis.circle") {
      Section(library.macName ?? "No Mac connected") {
        Button("Connect a Mac", systemImage: "qrcode.viewfinder") { isConnecting = true }
        if library.connection != .none {
          Button("Disconnect", systemImage: "xmark.circle", role: .destructive) {
            asksToDisconnect = true
          }
        }
      }
    }
  }

  @ViewBuilder private var notice: some View {
    switch library.connection {
    case .notReachable:
      Notice(
        symbol: "wifi.slash", title: "Your Mac can’t be reached",
        text: library.saved.isEmpty
          ? "Open Rosace there and turn on iPhone access in Settings. Both need the same Wi-Fi."
          : "Saved songs work without it. For the others, open Rosace there and turn on iPhone "
            + "access in Settings.",
        action: "Try again"
      ) { Task { await library.refresh() } }
    case .refused:
      Notice(
        symbol: "iphone.slash", title: "Your Mac no longer knows this iPhone",
        text: "It was removed there. Saved songs still work.", action: "Connect again"
      ) { isConnecting = true }
    default: EmptyView()
    }
  }

  @ViewBuilder private var empty: some View {
    if library.connection == .reachable {
      ContentUnavailableView(
        "No songs yet", systemImage: "music.note.list",
        description: Text("Add songs in Rosace on your Mac. They will appear here."))
    } else if library.connection == .unknown {
      RosaceMark(size: 90, isWaiting: true)
    }
  }
}

private struct SongRow: View {
  var song: Song
  var isSaved: Bool
  var isAway: Bool
  var progress: Double?

  var body: some View {
    HStack(spacing: 12) {
      VStack(alignment: .leading, spacing: 2) {
        Text(song.title).font(.body.weight(.medium)).foregroundStyle(Color.ink)
        Text(details).font(.subheadline).foregroundStyle(Color.faint)
      }
      .lineLimit(1)
      Spacer(minLength: 0)
      if let progress {
        RosaceMark(size: 24, progress: progress)
      } else if isSaved {
        Image(systemName: "arrow.down.circle.fill")
          .foregroundStyle(Color.rose)
          .accessibilityLabel("Saved on this iPhone")
      }
    }
    .padding(.vertical, 5)
    .opacity(isAway && !isSaved ? 0.45 : 1)
  }

  private var details: String {
    [song.artist, formatTime(song.duration), song.hasChords ? nil : "No chords yet"]
      .compactMap { $0 }.joined(separator: " · ")
  }
}

private struct Notice: View {
  var symbol: String
  var title: String
  var text: String
  var action: String
  var act: () -> Void

  var body: some View {
    VStack(alignment: .leading, spacing: 6) {
      Label(title, systemImage: symbol).font(.subheadline.weight(.semibold))
      Text(text).font(.footnote).foregroundStyle(Color.muted)
      Button(action, action: act)
        .font(.footnote.weight(.semibold))
        .foregroundStyle(Color.rose)
        .buttonStyle(.borderless)
        .padding(.top, 2)
    }
    .foregroundStyle(Color.ink)
    .frame(maxWidth: .infinity, alignment: .leading)
    .padding(14)
    .background(Color.roseMist, in: .rect(cornerRadius: 16))
    .listRowBackground(Color.clear)
    .listRowSeparator(.hidden)
    .listRowInsets(.init(top: 6, leading: 16, bottom: 10, trailing: 16))
  }
}
