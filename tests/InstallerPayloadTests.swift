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
        let pluginManifest = try install.json(install.plugin.appendingPathComponent("manifest.json"))
        let bundled = pluginManifest["Profiles"] as! [[String: Any]]
        let physicalNames = Set(bundled.filter { ($0["DeviceType"] as? Int ?? 0) == 0 }.map { $0["Name"] as! String })
        let mobileNames = Set(bundled.filter { $0["DeviceType"] as? Int == 3 }.map { $0["Name"] as! String })
        let initial = (try? install.json(payload.appendingPathComponent("initial-profile.json"))) ?? ["autoActivate": false]
        check(initial["autoActivate"] as? Bool == false)
        let name = (initial["profile"] as? String) ?? physicalNames.sorted()[0]
        let originals = (try? install.json(payload.appendingPathComponent("original-profile-index.json"))) ?? [:]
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
        check(count == physicalNames.count + originals.count - 1)
        check(try install.completeProfiles().0 == 0)
        check(try String(contentsOf: sentinel, encoding: .utf8) == "preserve")
        for (profileName, value) in index where physicalNames.contains(profileName) {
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
        if let mobileName = mobileNames.sorted().first {
            let mobileFolder = index[mobileName] as! String
            let mobileTarget = install.profiles.appendingPathComponent(mobileFolder)
            check(!fm.fileExists(atPath: mobileTarget.path))
            try fm.copyItem(at: payload.appendingPathComponent("Profiles/\(mobileFolder)"), to: mobileTarget)
            var mobileMetadata = try install.json(mobileTarget.appendingPathComponent("manifest.json"))
            let mobileModel = (mobileMetadata["Device"] as! [String: Any])["Model"]!
            mobileMetadata["Device"] = ["Model": mobileModel, "UUID": "mock-mobile-device"]
            mobileMetadata["InstalledByPluginUUID"] = Installation.pluginID
            mobileMetadata["PreconfiguredName"] = mobileName
            try JSONSerialization.data(withJSONObject: mobileMetadata).write(to: mobileTarget.appendingPathComponent("manifest.json"))
            check(try install.completeProfiles().0 == mobileNames.count - 1)
            check(try install.completeProfiles().0 == 0)
            for mobileName in mobileNames {
                let folder = index[mobileName] as! String
                let destination = install.profiles.appendingPathComponent(folder)
                let metadata = try install.json(destination.appendingPathComponent("manifest.json"))
                check((metadata["Device"] as! [String: String])["UUID"] == "mock-mobile-device")
                let source = payload.appendingPathComponent("Profiles/\(folder)")
                if let walker = fm.enumerator(at: source, includingPropertiesForKeys: [.isRegularFileKey]) {
                    for case let file as URL in walker where (try file.resourceValues(forKeys: [.isRegularFileKey])).isRegularFile == true {
                        let relative = String(file.path.dropFirst(source.path.count + 1))
                        if relative != "manifest.json" {
                            check(try Data(contentsOf: file) == Data(contentsOf: destination.appendingPathComponent(relative)))
                        }
                    }
                }
            }
            check(try Data(contentsOf: preferences) == preferenceBytes)
        }
        if !fm.fileExists(atPath: install.settings.path) {
            try fm.createDirectory(at: install.settings.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data("{\"preserve\":true}".utf8).write(to: install.settings)
        }
        let settings = try Data(contentsOf: install.settings)
        _ = try install.install()
        check(try Data(contentsOf: install.settings) == settings)
        print("Actual payload mock-home install passed: \(index.count + originals.count) profiles, assets/pages preserved, destination device, repeated install, unrelated file preserved.")
    }
}

