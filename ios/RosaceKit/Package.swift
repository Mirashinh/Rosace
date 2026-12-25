// swift-tools-version: 6.0
import PackageDescription

/// Everything of the iPhone app that is not a view, so that `swift test` can check it on a Mac.
let package = Package(
  name: "RosaceKit",
  platforms: [.iOS(.v18), .macOS(.v15)],
  products: [.library(name: "RosaceKit", targets: ["RosaceKit"])],
  targets: [
    .target(name: "RosaceKit"),
    .testTarget(
      name: "RosaceKitTests", dependencies: ["RosaceKit"], resources: [.copy("Fixtures")]),
  ]
)
