import AppKit
import Foundation

func png(size: Int, path: String, app: Bool) {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size,
                                  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                  isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    let s = CGFloat(size)
    NSColor(calibratedRed: 0.05, green: 0.12, blue: 0.14, alpha: 1).setFill()
    NSBezierPath(roundedRect: CGRect(x: 0, y: 0, width: s, height: s), xRadius: s * 0.22, yRadius: s * 0.22).fill()
    for y in 0..<3 {
        for x in 0..<3 {
            let active = (x == 1 && y == 1)
            (active ? NSColor.white : NSColor(calibratedRed: 0.24, green: 0.82, blue: 0.66, alpha: 1)).setFill()
            let side = s * 0.165
            NSBezierPath(roundedRect: CGRect(x: s * 0.19 + CGFloat(x) * s * 0.23, y: s * (app ? 0.19 : 0.30) + CGFloat(y) * s * 0.19,
                                             width: side, height: side * 0.82), xRadius: s * 0.025, yRadius: s * 0.025).fill()
        }
    }
    NSGraphicsContext.restoreGraphicsState()
    guard let data = bitmap.representation(using: .png, properties: [:]) else { exit(1) }
    try! data.write(to: URL(fileURLWithPath: path))
}
try! FileManager.default.createDirectory(atPath: ".build/EdenDeck.iconset", withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    png(size: size, path: ".build/EdenDeck.iconset/icon_\(size)x\(size).png", app: true)
    png(size: size * 2, path: ".build/EdenDeck.iconset/icon_\(size)x\(size)@2x.png", app: true)
}
for name in ["icon", "key"] {
    png(size: 72, path: "dist/com.alebialowas.edendeck.sdPlugin/images/\(name).png", app: false)
    png(size: 144, path: "dist/com.alebialowas.edendeck.sdPlugin/images/\(name)@2x.png", app: false)
}
