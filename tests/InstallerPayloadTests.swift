import Foundation

@main struct PayloadTests {
    static func main() throws {
        func check(_ value: Bool) { precondition(value) }
        let fm = FileManager.default
        let payload = URL(fileURLWithPath: CommandLine.arguments[1])
        let home = fm.temporaryDirectory.appendingPathComponent("eden-payload-home-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: home) }
        let install = Installation(home: home, payload: payload)
        try install.validatePayload()
        _ = try install.install()
        let index = try install.json(payload.appendingPathComponent("profile-index.json"))
        let initial = try install.json(payload.appendingPathComponent("initial-profile.json"))
        check(initial["autoActivate"] as? Bool == false)
        let name = (initial["profile"] as? String) ?? index.keys.sorted()[0]
        let originals = try install.json(payload.appendingPathComponent("original-profile-index.json"))
        let folder = index[name] as! String
        let source = payload.appendingPathComponent("Profiles/\(folder)")
        let target = install.profiles.appendingPathComponent(folder)
        try fm.createDirectory(at: install.profiles, withIntermediateDirectories: true)
        try fm.copyItem(at: source, to: target)
        var metadata = try install.json(target.appendingPathComponent("manifest.json"))
        let model = (metadata["Device"] as! [String: Any])["Model"]!
        metadata["Device"] = ["Model": model, "UUID": "mock-destination-device"]
        metadata["InstalledByPluginUUID"] = Installation.pluginID
        metadata["PreconfiguredName"] = name
        try JSONSerialization.data(withJSONObject: metadata).write(to: target.appendingPathComponent("manifest.json"))
        let sentinel = install.profiles.appendingPathComponent("unrelated.txt")
        try Data("preserve".utf8).write(to: sentinel)
        let preferences = home.appendingPathComponent("Library/Preferences/com.elgato.StreamDeck.plist")
        try fm.createDirectory(at: preferences.deletingLastPathComponent(), withIntermediateDirectories: true)
        let preferenceBytes = try PropertyListSerialization.data(fromPropertyList: ["InitialProfile": name], format: .xml, options: 0)
        try preferenceBytes.write(to: preferences)
        let (count, _) = try install.completeProfiles()
        check(try Data(contentsOf: preferences) == preferenceBytes)
        check(count == index.count + originals.count - 1)
        check(try install.completeProfiles().0 == 0)
        check(try String(contentsOf: sentinel, encoding: .utf8) == "preserve")
        for (_, value) in index {
            let folder = value as! String
            let root = payload.appendingPathComponent("Profiles/\(folder)")
            let destination = install.profiles.appendingPathComponent(folder)
            let metadata = try install.json(destination.appendingPathComponent("manifest.json"))
            check((metadata["Device"] as! [String: String])["UUID"] == "mock-destination-device")
            if let walker = fm.enumerator(at: root, includingPropertiesForKeys: [.isRegularFileKey]) {
                for case let f as URL in walker where (try f.resourceValues(forKeys: [.isRegularFileKey])).isRegularFile == true {
                    let relative = String(f.path.dropFirst(root.path.count + 1))
                    if relative != "manifest.json" {
                        check(try Data(contentsOf: f) == Data(contentsOf: destination.appendingPathComponent(relative)))
                    }
                }
            }
        }
        for (_, value) in originals {
            let folder = value as! String
            let original = install.profiles.appendingPathComponent(folder)
            let source = payload.appendingPathComponent("OriginalProfiles/\(folder)")
            let metadata = try install.json(original.appendingPathComponent("manifest.json"))
            check(metadata["InstalledByPluginUUID"] == nil)
            let sourceMetadata = try install.json(source.appendingPathComponent("manifest.json"))
            check((metadata["Pages"] as? NSDictionary)?.isEqual(sourceMetadata["Pages"] as? NSDictionary) == true)
            check((metadata["Device"] as! [String: String])["UUID"] == "mock-destination-device")
            if let walker = fm.enumerator(at: source, includingPropertiesForKeys: [.isRegularFileKey]) {
                for case let f as URL in walker where (try f.resourceValues(forKeys: [.isRegularFileKey])).isRegularFile == true {
                    let relative = String(f.path.dropFirst(source.path.count + 1))
                    if relative != "manifest.json" {
                        check(try Data(contentsOf: f) == Data(contentsOf: original.appendingPathComponent(relative)))
                    }
                }
            }
        }
        let settings = try Data(contentsOf: install.settings)
        _ = try install.install()
        check(try Data(contentsOf: install.settings) == settings)
        print("Actual payload mock-home install passed: \(index.count + originals.count) profiles, assets/pages preserved, destination device, repeated install, unrelated file preserved.")
    }
}
