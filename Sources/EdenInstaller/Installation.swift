import Foundation
import CryptoKit

struct InstallFailure: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

struct Installation {
    static let pluginID = "com.alebialowas.edendeck"
    let home: URL
    let payload: URL
    private let fm = FileManager.default
    var support: URL { home.appendingPathComponent("Library/Application Support/com.elgato.StreamDeck") }
    var app: URL { home.appendingPathComponent("Applications/Eden Deck.app") }
    var plugin: URL { support.appendingPathComponent("Plugins/\(Self.pluginID).sdPlugin") }
    var profiles: URL { support.appendingPathComponent("ProfilesV3") }
    var settings: URL { home.appendingPathComponent("Library/Application Support/EdenDeck/settings.json") }

    func json(_ url: URL) throws -> [String: Any] {
        guard let value = try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any] else {
            throw InstallFailure(message: "Arquivo inválido: \(url.lastPathComponent)")
        }
        return value
    }

    // All payload bytes are checked before changing the target home.
    func validatePayload() throws {
        let hashes = try json(payload.appendingPathComponent("integrity.json"))
        guard !hashes.isEmpty else { throw InstallFailure(message: "Pacote sem inventário de integridade.") }
        var found = Set<String>()
        guard let walker = fm.enumerator(at: payload, includingPropertiesForKeys: [.isSymbolicLinkKey, .isRegularFileKey]) else {
            throw InstallFailure(message: "Pacote indisponível.")
        }
        for case let file as URL in walker {
            let values = try file.resourceValues(forKeys: [.isSymbolicLinkKey, .isRegularFileKey])
            guard values.isSymbolicLink != true else { throw InstallFailure(message: "Link simbólico inesperado no pacote.") }
            if values.isRegularFile == true {
                let relative = String(file.resolvingSymlinksInPath().path.dropFirst(payload.resolvingSymlinksInPath().path.count + 1))
                if relative == "integrity.json" { continue }
                found.insert(relative)
                let hash = SHA256.hash(data: try Data(contentsOf: file)).map { String(format: "%02x", $0) }.joined()
                guard hashes[relative] as? String == hash else { throw InstallFailure(message: "Pacote incompleto ou alterado; gere-o novamente.") }
            }
        }
        guard found == Set(hashes.keys) else { throw InstallFailure(message: "Inventário do pacote não corresponde aos arquivos.") }
    }

    func backupDirectory() throws -> URL {
        let destination = home.appendingPathComponent("Library/Application Support/EdenDeck/Backups/\(UUID().uuidString)")
        try fm.createDirectory(at: destination, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        return destination
    }

    // Move previous installations aside; restore them if any replacement fails.
    func install() throws -> URL {
        try validatePayload()
        let sources = [payload.appendingPathComponent("Eden Deck.app"), payload.appendingPathComponent("\(Self.pluginID).sdPlugin")]
        for file in [sources[0].appendingPathComponent("Contents/MacOS/EdenDeck"), sources[1].appendingPathComponent("EdenBridge")] {
            guard fm.isExecutableFile(atPath: file.path) else { throw InstallFailure(message: "O instalador está incompleto. Gere o pacote novamente.") }
        }
        let backup = try backupDirectory()
        let destinations = [app, plugin]
        var replaced: [(URL, URL?)] = []
        var stages: [URL] = []
        var addedSettings = false
        do {
            for (source, destination) in zip(sources, destinations) {
                try fm.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
                let stage = destination.deletingLastPathComponent().appendingPathComponent(".eden-install-\(UUID().uuidString)")
                stages.append(stage)
                try fm.copyItem(at: source, to: stage)
                let previous = backup.appendingPathComponent(destination.lastPathComponent)
                let existed = fm.fileExists(atPath: destination.path)
                if existed { try fm.moveItem(at: destination, to: previous) }
                replaced.append((destination, existed ? previous : nil))
                try fm.moveItem(at: stage, to: destination)
            }
            let sourceSettings = payload.appendingPathComponent("settings.json")
            if !fm.fileExists(atPath: settings.path), fm.fileExists(atPath: sourceSettings.path) {
                try fm.createDirectory(at: settings.deletingLastPathComponent(), withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
                try fm.copyItem(at: sourceSettings, to: settings)
                addedSettings = true
                try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: settings.path)
            }
        } catch {
            var recoveryErrors: [String] = []
            for (destination, previous) in replaced.reversed() {
                do {
                    if fm.fileExists(atPath: destination.path) { try fm.removeItem(at: destination) }
                    if let previous { try fm.moveItem(at: previous, to: destination) }
                } catch { recoveryErrors.append(error.localizedDescription) }
            }
            if addedSettings { try? fm.removeItem(at: settings) }
            for stage in stages { try? fm.removeItem(at: stage) }
            if !recoveryErrors.isEmpty {
                throw InstallFailure(message: "Falha na instalação e na restauração. Backup: \(backup.path). \(recoveryErrors.joined(separator: "; "))")
            }
            throw error
        }
        return backup
    }

    func missingProfiles() throws -> [(URL, [String: Any])] {
        try validatePayload()
        let manifest = try json(plugin.appendingPathComponent("manifest.json"))
        guard manifest["UUID"] as? String == Self.pluginID,
              let bundled = manifest["Profiles"] as? [[String: Any]] else {
            throw InstallFailure(message: "Instale primeiro o aplicativo e o plugin.")
        }
        let folders = (try? fm.contentsOfDirectory(at: profiles, includingPropertiesForKeys: nil)) ?? []
        var installed: [String: [String: Any]] = [:]
        for folder in folders where folder.pathExtension == "sdProfile" {
            let metadata = try json(folder.appendingPathComponent("manifest.json"))
            if metadata["InstalledByPluginUUID"] as? String == Self.pluginID, let name = metadata["PreconfiguredName"] as? String {
                guard installed[name] == nil else { throw InstallFailure(message: "Há perfis duplicados. Revise-os no Stream Deck antes de continuar.") }
                installed[name] = metadata
            }
        }
        // Each device type needs its own native import. Never infer a Mobile
        // association from the physical deck (or copy its device UUID).
        var devicesByType: [Int: [String: Any]] = [:]
        for profile in bundled {
            guard let name = profile["Name"] as? String else {
                throw InstallFailure(message: "Manifesto de perfis inválido.")
            }
            let type = profile["DeviceType"] as? Int ?? 0
            guard type == 0 || type == 3 else {
                throw InstallFailure(message: "Tipo de dispositivo não suportado pelo pacote.")
            }
            guard let metadata = installed[name] else { continue }
            guard let device = metadata["Device"] as? [String: Any],
                  let id = device["UUID"] as? String, !id.isEmpty,
                  let model = device["Model"] as? String, !model.isEmpty else {
                throw InstallFailure(message: "Importação nativa sem associação de dispositivo válida.")
            }
            if let previous = devicesByType[type], !(previous as NSDictionary).isEqual(to: device) {
                throw InstallFailure(message: "Há perfis do mesmo tipo associados a dispositivos diferentes. Revise-os no Stream Deck antes de continuar.")
            }
            devicesByType[type] = device
        }
        guard !devicesByType.isEmpty else {
            throw InstallFailure(message: "No Eden Deck, escolha o dispositivo, abra Correspondências, selecione o perfil inicial indicado na janela e clique em Ativar perfil agora. Aceite a importação no Stream Deck e tente novamente. Faça essa importação separadamente para o Mobile e para o dispositivo físico.")
        }
        var missing: [(URL, [String: Any])] = []
        let index = try json(payload.appendingPathComponent("profile-index.json"))
        for profile in bundled {
            guard let name = profile["Name"] as? String, let folder = index[name] as? String,
                  !folder.contains("/"), !folder.contains("\\"), folder != "..", folder.hasSuffix(".sdProfile") else {
                throw InstallFailure(message: "Índice de perfis inválido.")
            }
            if installed[name] != nil { continue }
            let type = profile["DeviceType"] as? Int ?? 0
            // An unimported family is intentionally left untouched.
            guard let device = devicesByType[type] else { continue }
            guard !fm.fileExists(atPath: profiles.appendingPathComponent(folder).path) else {
                throw InstallFailure(message: "Já existe um perfil com o mesmo identificador sem associação ao plugin. Revise-o no Stream Deck.")
            }
            let source = payload.appendingPathComponent("Profiles/\(folder)")
            var metadata = try json(source.appendingPathComponent("manifest.json"))
            // Elgato's own device-model map identifies both generations as Mobile:
            // marketplace-connect-for-obs / elgato-stream-deck-widgets.cpp.
            let mobileModels: Set<String> = ["VSD/WiFi", "VSD2/WiFi"]
            guard let expected = metadata["Device"] as? [String: Any],
                  let model = expected["Model"] as? String,
                  let targetModel = device["Model"] as? String,
                  model == targetModel || (type == 3 && mobileModels.contains(model) && mobileModels.contains(targetModel)) else {
                throw InstallFailure(message: "O modelo do Stream Deck não corresponde à variante importada. Nenhum perfil será copiado.")
            }
            metadata["Device"] = device
            metadata["InstalledByPluginUUID"] = Self.pluginID
            metadata["PreconfiguredName"] = name
            metadata["ReadOnly"] = false
            missing.append((source, metadata))
        }
        // The original menu is independent of the plugin and never gets an OCR rule.
        let originalIndex = payload.appendingPathComponent("original-profile-index.json")
        // The optional original archive is the physical 15-key menu. Do not
        // transplant it onto Mobile or infer an association from another family.
        if let device = devicesByType[0], fm.fileExists(atPath: originalIndex.path) {
            let originals = try json(originalIndex)
            guard originals.count == 1, let folder = originals["profiles/eden-original"] as? String,
                  !folder.contains("/"), !folder.contains("\\"), folder.hasSuffix(".sdProfile") else {
                throw InstallFailure(message: "Índice do Eden original inválido.")
            }
            let source = payload.appendingPathComponent("OriginalProfiles/\(folder)")
            var metadata = try json(source.appendingPathComponent("manifest.json"))
            guard metadata["Name"] as? String == "Eden",
                  (metadata["Device"] as? [String: String])?["Model"] == device["Model"] as? String else {
                throw InstallFailure(message: "O Eden original não corresponde ao dispositivo de destino.")
            }
            let candidates = try folders.filter { folder in
                guard folder.pathExtension == "sdProfile" else { return false }
                let existing = try json(folder.appendingPathComponent("manifest.json"))
                return (existing["Name"] as? String)?.lowercased() == "eden" &&
                    (existing["Device"] as? NSDictionary)?.isEqual(to: device) == true
            }
            guard candidates.count <= 1 else {
                throw InstallFailure(message: "Há mais de um Eden original neste dispositivo; revise no Stream Deck.")
            }
            if candidates.isEmpty {
                guard !fm.fileExists(atPath: profiles.appendingPathComponent(folder).path) else {
                    throw InstallFailure(message: "O identificador do Eden original já existe; nenhum perfil será substituído.")
                }
                metadata["Device"] = device
                // Do not register it as a plugin profile or change Stream Deck preferences.
                missing.append((source, metadata))
            }
        }
        return missing
    }

    // Stream Deck must be closed before calling this, so its metadata is flushed.
    func completeProfiles() throws -> (Int, URL?) {
        let missing = try missingProfiles()
        if missing.isEmpty { return (0, nil) }
        let backup = try backupDirectory()
        try fm.copyItem(at: profiles, to: backup.appendingPathComponent("ProfilesV3"))
        let preferences = home.appendingPathComponent("Library/Preferences/com.elgato.StreamDeck.plist")
        if fm.fileExists(atPath: preferences.path) { try fm.copyItem(at: preferences, to: backup.appendingPathComponent(preferences.lastPathComponent)) }
        var added: [URL] = []
        let stage = support.appendingPathComponent(".eden-profiles-\(UUID().uuidString)")
        try fm.createDirectory(at: stage, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: stage) }
        do {
            for (source, metadata) in missing {
                let temporary = stage.appendingPathComponent(source.lastPathComponent)
                try fm.copyItem(at: source, to: temporary)
                try JSONSerialization.data(withJSONObject: metadata, options: [.prettyPrinted, .sortedKeys]).write(to: temporary.appendingPathComponent("manifest.json"), options: .atomic)
                let destination = profiles.appendingPathComponent(source.lastPathComponent)
                try fm.moveItem(at: temporary, to: destination)
                added.append(destination)
            }
        } catch {
            for destination in added { try? fm.removeItem(at: destination) }
            throw error
        }
        return (missing.count, backup)
    }
}

