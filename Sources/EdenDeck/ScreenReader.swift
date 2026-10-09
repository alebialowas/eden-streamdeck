import AppKit
import ScreenCaptureKit
import Vision

struct Reading {
    let text: String
    let image: CGImage
}

enum ReaderError: LocalizedError {
    case invalidRegion, changedDisplay
    var errorDescription: String? {
        switch self {
        case .invalidRegion: return "Selecione uma área com pelo menos 20 × 12 pontos."
        case .changedDisplay: return "O monitor ou sua resolução mudou. Selecione a área novamente."
        }
    }
}

enum ScreenReader {
    static func rectangle(_ region: CaptureRegion) throws -> CGRect {
        let rect = CGRect(x: region.x, y: region.y, width: region.width, height: region.height)
        guard region.x.isFinite, region.y.isFinite, region.width.isFinite, region.height.isFinite,
              region.width >= 20, region.height >= 12 else { throw ReaderError.invalidRegion }
        let bounds = CGDisplayBounds(region.displayID)
        let saved = CGRect(x: region.screenX, y: region.screenY, width: region.screenWidth, height: region.screenHeight)
        guard CGDisplayIsActive(region.displayID) != 0, bounds == saved, bounds.contains(rect) else { throw ReaderError.changedDisplay }
        return rect
    }

    static func recognize(_ image: CGImage) throws -> String {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        let supported = try request.supportedRecognitionLanguages()
        request.recognitionLanguages = ["pt-BR", "en-US"].filter { supported.contains($0) }
        request.usesLanguageCorrection = true
        request.customWords = ["calcâneo", "lombossacra", "cavum", "escanometria", "tibiotársica", "sacrococcígea"]
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        return (request.results ?? []).compactMap { result in
            guard let text = result.topCandidates(1).first, text.confidence >= 0.35 else { return nil }
            return text.string
        }.joined(separator: "\n")
    }

    static func read(_ region: CaptureRegion) async throws -> Reading {
        _ = try rectangle(region)
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        guard let display = content.displays.first(where: { $0.displayID == region.displayID }) else { throw ReaderError.changedDisplay }
        // Exclude our own controls so the preview cannot feed back into the next OCR reading.
        let ownApp = content.applications.filter { $0.processID == ProcessInfo.processInfo.processIdentifier }
        let filter = SCContentFilter(display: display, excludingApplications: ownApp, exceptingWindows: [])
        let config = SCStreamConfiguration()
        config.sourceRect = CGRect(x: region.x - region.screenX, y: region.y - region.screenY,
                                   width: region.width, height: region.height)
        config.width = Int(ceil(region.width * Double(filter.pointPixelScale)))
        config.height = Int(ceil(region.height * Double(filter.pointPixelScale)))
        config.showsCursor = false
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        let text = try await Task.detached(priority: .utility) { try recognize(image) }.value
        return Reading(text: text, image: image)
    }
}

@MainActor final class RegionSelector {
    private var windows: [NSWindow] = []
    private var completion: ((CaptureRegion?) -> Void)?

    func select(completion: @escaping (CaptureRegion?) -> Void) {
        self.completion = completion
        NSApp.activate(ignoringOtherApps: true)
        for screen in NSScreen.screens {
            let window = SelectionWindow(contentRect: screen.frame, styleMask: [.borderless], backing: .buffered, defer: false)
            window.backgroundColor = .clear
            window.isOpaque = false
            window.level = .screenSaver
            window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
            window.isReleasedWhenClosed = false
            let view = SelectionView(frame: CGRect(origin: .zero, size: screen.frame.size))
            view.done = { [weak self] rect in
                guard let rect, rect.width >= 20, rect.height >= 12,
                      let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else {
                    self?.finish(nil); return
                }
                let id = CGDirectDisplayID(number.uint32Value)
                let bounds = CGDisplayBounds(id)
                // AppKit has a bottom-left origin; ScreenCaptureKit uses display space, top-left.
                let region = CaptureRegion(displayID: id, x: bounds.minX + rect.minX,
                                           y: bounds.minY + screen.frame.height - rect.maxY,
                                           width: rect.width, height: rect.height,
                                           screenX: bounds.minX, screenY: bounds.minY,
                                           screenWidth: bounds.width, screenHeight: bounds.height)
                self?.finish(region)
            }
            window.contentView = view
            window.makeKeyAndOrderFront(nil)
            window.makeFirstResponder(view)
            windows.append(window)
        }
    }

    private func finish(_ region: CaptureRegion?) {
        for window in windows { window.orderOut(nil); window.close() }
        windows = []
        let callback = completion
        completion = nil
        callback?(region)
    }
}

private class SelectionWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

private class SelectionView: NSView {
    var done: ((CGRect?) -> Void)?
    var start: CGPoint?
    var selected: CGRect?
    override var acceptsFirstResponder: Bool { true }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .crosshair) }
    override func mouseDown(with event: NSEvent) {
        window?.makeKey()
        start = convert(event.locationInWindow, from: nil)
        selected = nil
        needsDisplay = true
    }
    override func mouseDragged(with event: NSEvent) {
        guard let start else { return }
        let p = convert(event.locationInWindow, from: nil)
        selected = CGRect(x: min(start.x, p.x), y: min(start.y, p.y), width: abs(p.x - start.x), height: abs(p.y - start.y)).intersection(bounds)
        needsDisplay = true
    }
    override func mouseUp(with event: NSEvent) { mouseDragged(with: event); done?(selected) }
    override func keyDown(with event: NSEvent) { if event.keyCode == 53 { done?(nil) } }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.black.withAlphaComponent(0.24).setFill()
        bounds.fill()
        if let selected {
            NSColor.systemMint.withAlphaComponent(0.16).setFill()
            selected.fill()
            NSColor.systemMint.setStroke()
            let path = NSBezierPath(rect: selected); path.lineWidth = 2; path.stroke()
        }
        let text = "Arraste sobre o nome do exame  •  Esc para cancelar"
        let attrs: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: 22, weight: .semibold), .foregroundColor: NSColor.white]
        let size = (text as NSString).size(withAttributes: attrs)
        (text as NSString).draw(at: CGPoint(x: max(20, (bounds.width - size.width) / 2), y: bounds.height - 80), withAttributes: attrs)
    }
}
