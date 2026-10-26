import Foundation
import CryptoKit

@main struct InstallerTests {
    static func main() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("eden-installer-test-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: root) }
        let payload = root.appendingPathComponent("Payload")
        let home = root.appendingPathComponent("Home")
        let install = Installation(home: home, payload: payload)
        func write(_ url: URL, _ text: String) throws {
            try fm.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data(text.utf8).write(to: url)
        }
        func json(_ url: URL, _ value: [String: Any]) throws {
            try write(url, String(data: JSONSerialization.data(withJSONObject: value), encoding: .utf8)!)
        }
        func expectFailure(_ action: () throws -> Void) {
            do { try action(); fatalError("Expected operation to fail") } catch {}
        }
        func check(_ value: Bool) { precondition(value) }
        func read(_ url: URL) throws -> String { try String(contentsOf: url, encoding: .utf8) }
        func seal() throws {
            var hashes: [String: String] = [:]
            if let walker = fm.enumerator(at: payload, includingPropertiesForKeys: [.isRegularFileKey]) {
                for case let file as URL in walker where (try file.resourceValues(forKeys: [.isRegularFileKey])).isRegularFile == true {
                    let relative = String(file.resolvingSymlinksInPath().path.dropFirst(payload.resolvingSymlinksInPath().path.count + 1))
                    if relative != "integrity.json" {
                        hashes[relative] = SHA256.hash(data: try Data(contentsOf: file)).map { String(format: "%02x", $0) }.joined()
                    }
                }
            }
            try json(payload.appendingPathComponent("integrity.json"), hashes)
        }
        let appBinary = payload.appendingPathComponent("Eden Deck.app/Contents/MacOS/EdenDeck")
        let bridge = payload.appendingPathComponent("com.alebialowas.edendeck.sdPlugin/EdenBridge")
        try write(appBinary, "new-app")
        try write(bridge, "new-bridge")
        for path in [appBinary, bridge] { try fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: path.path) }
        try json(payload.appendingPathComponent("com.alebialowas.edendeck.sdPlugin/manifest.json"), ["UUID": Installation.pluginID, "Profiles": [["Name": "profiles/a"], ["Name": "profiles/b"]]])
        try json(payload.appendingPathComponent("profile-index.json"), ["profiles/a": "A.sdProfile", "profiles/b": "B.sdProfile"])
        try write(payload.appendingPathComponent("settings.json"), "new-settings")
        try write(install.app.appendingPathComponent("Contents/MacOS/EdenDeck"), "old-app")
        try write(install.plugin.appendingPathComponent("EdenBridge"), "old-bridge")
        try write(install.settings, "personal-settings")
        try seal()
        let backup = try install.install()
        check(try read(backup.appendingPathComponent("Eden Deck.app/Contents/MacOS/EdenDeck")) == "old-app")
        check(try read(install.settings) == "personal-settings")
        check(try read(install.app.appendingPathComponent("Contents/MacOS/EdenDeck")) == "new-app")
        // A missing payload is detected before replacing anything.
        try fm.removeItem(at: bridge)
        expectFailure { _ = try install.install() }
        check(try read(install.app.appendingPathComponent("Contents/MacOS/EdenDeck")) == "new-app")
        // Fail while installing the plugin, after replacing the app, and restore the app.
        try write(bridge, "new-bridge")
        try fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: bridge.path)
        try seal()
        let rollback = Installation(home: root.appendingPathComponent("Rollback"), payload: payload)
        try write(rollback.app.appendingPathComponent("Contents/MacOS/EdenDeck"), "original")
        try write(rollback.support.appendingPathComponent("Plugins"), "not-a-directory")
        expectFailure { _ = try rollback.install() }
        check(try read(rollback.app.appendingPathComponent("Contents/MacOS/EdenDeck")) == "original")
        expectFailure { _ = try install.completeProfiles() }
        let device: [String: Any] = ["Model": "20GBA9901", "UUID": "destination-device"]
        let existing = install.profiles.appendingPathComponent("A.sdProfile")
        try json(existing.appendingPathComponent("manifest.json"), ["Device": device, "InstalledByPluginUUID": Installation.pluginID, "PreconfiguredName": "profiles/a", "Name": "Custom A"])
        try write(existing.appendingPathComponent("personal.txt"), "edited")
        try json(payload.appendingPathComponent("Profiles/B.sdProfile/manifest.json"), ["Device": ["Model": "20GBA9901", "UUID": "origin"]])
        try seal()
        let (count, profileBackup) = try install.completeProfiles()
        assert(count == 1 && profileBackup != nil)
        let metadata = try install.json(install.profiles.appendingPathComponent("B.sdProfile/manifest.json"))
        assert((metadata["Device"] as? [String: String])?["UUID"] == "destination-device")
        assert(metadata["ReadOnly"] as? Bool == false)
        check(try read(existing.appendingPathComponent("personal.txt")) == "edited")
        check(try install.completeProfiles().0 == 0)
        // Device mismatch is rejected before any profile is copied.
        try fm.removeItem(at: install.profiles.appendingPathComponent("B.sdProfile"))
        try json(payload.appendingPathComponent("Profiles/B.sdProfile/manifest.json"), ["Device": ["Model": "other-model"]])
        expectFailure { _ = try install.completeProfiles() }
        assert(!fm.fileExists(atPath: install.profiles.appendingPathComponent("B.sdProfile").path))
        try seal()
        try install.validatePayload()
        try write(payload.appendingPathComponent("unexpected.txt"), "extra")
        expectFailure { try install.validatePayload() }
        try fm.removeItem(at: payload.appendingPathComponent("unexpected.txt"))
        try write(appBinary, "tampered")
        expectFailure { _ = try install.install() }
        check(try read(install.app.appendingPathComponent("Contents/MacOS/EdenDeck")) == "new-app")
        // Migrate the original menu independently; preserve an existing original.
        try write(appBinary, "new-app")
        try json(payload.appendingPathComponent("Profiles/B.sdProfile/manifest.json"), ["Device": ["Model": "20GBA9901"]])
        try json(payload.appendingPathComponent("original-profile-index.json"), ["profiles/eden-original": "LEGACY.sdProfile"])
        try json(payload.appendingPathComponent("OriginalProfiles/LEGACY.sdProfile/manifest.json"), ["Name": "Eden", "Device": ["Model": "20GBA9901", "UUID": "origin"]])
        try write(payload.appendingPathComponent("OriginalProfiles/LEGACY.sdProfile/menu.txt"), "original-menu")
        try seal()
        let (migrated, _) = try install.completeProfiles()
        check(migrated == 2)
        let original = install.profiles.appendingPathComponent("LEGACY.sdProfile")
        let originalMetadata = try install.json(original.appendingPathComponent("manifest.json"))
        check(originalMetadata["InstalledByPluginUUID"] == nil)
        check((originalMetadata["Device"] as? [String: String])?["UUID"] == "destination-device")
        try write(original.appendingPathComponent("menu.txt"), "personalized-menu")
        check(try install.completeProfiles().0 == 0)
        check(try read(original.appendingPathComponent("menu.txt")) == "personalized-menu")
        try fm.removeItem(at: original)
        try json(original.appendingPathComponent("manifest.json"), ["Name": "Unrelated", "Device": device])
        expectFailure { _ = try install.completeProfiles() }
        check(try install.json(original.appendingPathComponent("manifest.json"))["Name"] as? String == "Unrelated")
        // Two device families: physical and Mobile must never share UUIDs.
        // The synthetic model below is fixture data, not a production model ID.
        try fm.removeItem(at: payload.appendingPathComponent("original-profile-index.json"))
        let manifestURL = payload.appendingPathComponent("com.alebialowas.edendeck.sdPlugin/manifest.json")
        let dualManifest: [String: Any] = ["UUID": Installation.pluginID, "Profiles": [
            ["Name": "profiles/a", "DeviceType": 0], ["Name": "profiles/b", "DeviceType": 0],
            ["Name": "profiles/mobile-a", "DeviceType": 3], ["Name": "profiles/mobile-b", "DeviceType": 3]]]
        try json(manifestURL, dualManifest)
        try json(install.plugin.appendingPathComponent("manifest.json"), dualManifest)
        try json(payload.appendingPathComponent("profile-index.json"), ["profiles/a": "A.sdProfile", "profiles/b": "B.sdProfile", "profiles/mobile-a": "MA.sdProfile", "profiles/mobile-b": "MB.sdProfile"])
        try json(payload.appendingPathComponent("Profiles/MB.sdProfile/manifest.json"), ["Device": ["Model": "synthetic-mobile-model", "UUID": ""]])
        try seal()
        // Having a physical native import alone must not install Mobile copies.
        check(try install.completeProfiles().0 == 0)
        check(!fm.fileExists(atPath: install.profiles.appendingPathComponent("MB.sdProfile").path))
        let mobileDevice = ["Model": "synthetic-mobile-model", "UUID": "mobile-device"]
        let mobileSeed = install.profiles.appendingPathComponent("MA.sdProfile")
        try json(mobileSeed.appendingPathComponent("manifest.json"), ["Device": mobileDevice, "InstalledByPluginUUID": Installation.pluginID, "PreconfiguredName": "profiles/mobile-a", "Name": "Personalized Mobile A"])
        try write(mobileSeed.appendingPathComponent("personal.txt"), "mobile-edited")
        check(try install.completeProfiles().0 == 1)
        let mobileMetadata = try install.json(install.profiles.appendingPathComponent("MB.sdProfile/manifest.json"))
        check((mobileMetadata["Device"] as? [String: String])?["UUID"] == "mobile-device")
        check(try read(mobileSeed.appendingPathComponent("personal.txt")) == "mobile-edited")
        check(try read(existing.appendingPathComponent("personal.txt")) == "edited")
        check(try install.completeProfiles().0 == 0)
        // Two same-type devices remain ambiguous; refuse rather than choosing one.
        var wrongMobile = mobileMetadata
        wrongMobile["Device"] = ["Model": "synthetic-mobile-model", "UUID": "other-mobile"]
        try json(install.profiles.appendingPathComponent("MB.sdProfile/manifest.json"), wrongMobile)
        expectFailure { _ = try install.missingProfiles() }
        // A missing model-compatible variant is rejected before any writes.
        try fm.removeItem(at: install.profiles.appendingPathComponent("MB.sdProfile"))
        try json(payload.appendingPathComponent("Profiles/MB.sdProfile/manifest.json"), ["Device": ["Model": "different-synthetic-model"]])
        try seal()
        expectFailure { _ = try install.completeProfiles() }
        check(!fm.fileExists(atPath: install.profiles.appendingPathComponent("MB.sdProfile").path))
        // Elgato Mobile generations share a family, but retain native metadata.
        try json(mobileSeed.appendingPathComponent("manifest.json"), ["Device": ["Model": "VSD2/WiFi", "UUID": "mobile-device"], "InstalledByPluginUUID": Installation.pluginID, "PreconfiguredName": "profiles/mobile-a"])
        try json(payload.appendingPathComponent("Profiles/MB.sdProfile/manifest.json"), ["Device": ["Model": "VSD/WiFi", "UUID": ""]])
        try seal()
        check(try install.completeProfiles().0 == 1)
        check((try install.json(install.profiles.appendingPathComponent("MB.sdProfile/manifest.json"))["Device"] as? [String: String])?["Model"] == "VSD2/WiFi")
        // Mobile-only import works and does not install physical profiles/menu.
        let mobileOnly = Installation(home: root.appendingPathComponent("MobileOnly"), payload: payload)
        try json(mobileOnly.plugin.appendingPathComponent("manifest.json"), dualManifest)
        try json(mobileOnly.profiles.appendingPathComponent("MA.sdProfile/manifest.json"), ["Device": mobileDevice, "InstalledByPluginUUID": Installation.pluginID, "PreconfiguredName": "profiles/mobile-a"])
        try json(payload.appendingPathComponent("Profiles/MB.sdProfile/manifest.json"), ["Device": ["Model": "synthetic-mobile-model", "UUID": ""]])
        try seal()
        check(try mobileOnly.completeProfiles().0 == 1)
        check(!fm.fileExists(atPath: mobileOnly.profiles.appendingPathComponent("B.sdProfile").path))
        print("Installer tests passed: backups, settings preservation, native import, physical/Mobile isolation, idempotence and model mismatch.")
    }
}

