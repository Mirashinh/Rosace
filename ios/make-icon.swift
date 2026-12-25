// Draws the app icon from the icon of the Mac's interface. Run in this folder: swift make-icon.swift
import AppKit

let source = try String(contentsOfFile: "../frontend/public/icon.svg", encoding: .utf8)
// iOS rounds the corners itself, and refuses an icon with transparent ones.
let square = source.replacingOccurrences(of: #" rx="22.500""#, with: "")
precondition(square != source, "The icon changed: remove its rounded corners here in another way")

let size = 1024
let picture = NSImage(data: Data(square.utf8))!
let context = CGContext(
  data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
  space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
picture.draw(in: NSRect(x: 0, y: 0, width: size, height: size))
let png = NSBitmapImageRep(cgImage: context.makeImage()!).representation(
  using: .png, properties: [:])!
try png.write(to: URL(fileURLWithPath: "Rosace/Assets.xcassets/AppIcon.appiconset/icon.png"))
