import AppKit
import Foundation

@main struct OCRTests {
    static func main() throws {
        for text in ["RX CALCÂNEO DIREITO", "COLUNA LOMBAR", "IDADE ÓSSEA"] {
            let image = NSImage(size: CGSize(width: 850, height: 120))
            image.lockFocus()
            NSColor.white.setFill()
            CGRect(x: 0, y: 0, width: 850, height: 120).fill()
            (text as NSString).draw(at: CGPoint(x: 20, y: 40), withAttributes: [.font: NSFont.systemFont(ofSize: 38), .foregroundColor: NSColor.black])
            image.unlockFocus()
            let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil)!
            let actual = try ScreenReader.recognize(cg)
            guard TextMatcher.normalize(actual) == TextMatcher.normalize(text) else { fatalError("OCR esperado \(text), obtido \(actual)") }
        }
        print("OCR Apple Vision: 3 imagens sintéticas reconhecidas corretamente.")
    }
}
