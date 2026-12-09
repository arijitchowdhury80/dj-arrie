import AppKit
import Foundation

// A track entering a playlist, rendered at the Mac icon master size.
let n = 1024
guard CommandLine.arguments.count == 2,
      let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n,
                                    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                    colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
      let context = NSGraphicsContext(bitmapImageRep: bitmap) else { exit(2) }
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = context
func rgb(_ hex: Int) -> NSColor {
    NSColor(srgbRed: CGFloat((hex >> 16) & 255)/255, green: CGFloat((hex >> 8) & 255)/255,
            blue: CGFloat(hex & 255)/255, alpha: 1)
}
let tile = NSBezierPath(roundedRect: NSRect(x: 56, y: 56, width: 912, height: 912), xRadius: 213, yRadius: 213)
NSGradient(starting: rgb(0x26334B), ending: rgb(0x0C1422))?.draw(in: tile, angle: -45)
let disc = NSBezierPath(ovalIn: NSRect(x: 212, y: 207, width: 600, height: 600))
rgb(0x182436).setFill()
disc.fill()
rgb(0x5E7191).setStroke()
disc.lineWidth = 18
disc.stroke()
for diameter in [514.0, 451.0, 386.0] {
    let groove = NSBezierPath(ovalIn: NSRect(x: 512-diameter/2, y: 507-diameter/2, width: diameter, height: diameter))
    rgb(0x455978).setStroke()
    groove.lineWidth = 8
    groove.stroke()
}
let playlist = NSBezierPath(roundedRect: NSRect(x: 495, y: 318, width: 251, height: 380),
                           xRadius: 45, yRadius: 45)
NSGradient(starting: rgb(0x78F4CB), ending: rgb(0x39CDB4))?.draw(in: playlist, angle: -90)
let rows = NSBezierPath()
for y in [606.0, 508.0, 410.0] {
    rows.move(to: NSPoint(x: 566, y: y))
    rows.line(to: NSPoint(x: 675, y: y))
}
rows.lineWidth = 25
rows.lineCapStyle = .round
rgb(0x102234).setStroke()
rows.stroke()

let arrow = NSBezierPath()
arrow.move(to: NSPoint(x: 284, y: 508))
arrow.line(to: NSPoint(x: 441, y: 508))
arrow.move(to: NSPoint(x: 378, y: 570))
arrow.line(to: NSPoint(x: 441, y: 508))
arrow.line(to: NSPoint(x: 378, y: 446))
arrow.lineWidth = 30
arrow.lineCapStyle = .round
arrow.lineJoinStyle = .round
rgb(0xD9FAF4).setStroke()
arrow.stroke()
NSGraphicsContext.restoreGraphicsState()
guard let data = bitmap.representation(using: .png, properties: [:]) else { exit(2) }
try data.write(to: URL(fileURLWithPath: CommandLine.arguments[1]), options: .atomic)
