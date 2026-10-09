import AppKit
import SwiftUI

@main struct Preview {
    @MainActor static func main() throws {
        _ = NSApplication.shared
        NSApp.appearance = NSAppearance(named: .aqua)
        let model = AppModel()
        model.settings.rules = try JSONDecoder().decode([ProfileRule].self, from: Data(contentsOf: URL(fileURLWithPath: ".local/prepared/rules.json")))
        model.selectedRule = "calcaneo"
        model.loadRule()
        model.matchName = "Calcâneo"
        model.lastText = "RX CALCÂNEO DIREITO"
        model.status = "Prévia visual com texto sintético."
        let host = NSHostingView(rootView: ContentView(model: model).background(Color.white).environment(\.colorScheme, .light))
        host.frame = NSRect(x: 0, y: 0, width: 960, height: 740)
        let window = NSWindow(contentRect: host.frame, styleMask: [.titled], backing: .buffered, defer: false)
        window.contentView = host
        host.layoutSubtreeIfNeeded()
        RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.5))
        for (tab, name) in [(0, "reading"), (1, "rules"), (2, "setup")] {
            model.selectedTab = tab
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.2))
            host.layoutSubtreeIfNeeded()
            guard let bitmap = host.bitmapImageRepForCachingDisplay(in: host.bounds) else { fatalError("Sem bitmap") }
            host.cacheDisplay(in: host.bounds, to: bitmap)
            guard let data = bitmap.representation(using: .png, properties: [:]) else { fatalError("Sem PNG") }
            try data.write(to: URL(fileURLWithPath: ".local/preview-\(name).png"))
        }
        print("Três telas renderizadas em .local/preview-*.png")
    }
}
