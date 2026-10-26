import Foundation

enum EdenPaths {
    #if TESTING
    static let directory = URL(fileURLWithPath: ProcessInfo.processInfo.environment["EDEN_DECK_DATA_DIR"]!)
    #else
    static let directory = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/EdenDeck", isDirectory: true)
    #endif
    static let settings = directory.appendingPathComponent("settings.json")
    static let command = directory.appendingPathComponent("command.json")
    static let status = directory.appendingPathComponent("bridge-status.json")
    static func prepare() throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
    }
    static func write<T: Encodable>(_ value: T, to url: URL) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(value).write(to: url, options: [.atomic])
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url.path)
    }
    static func read<T: Decodable>(_ type: T.Type, at url: URL) throws -> T {
        try JSONDecoder().decode(type, from: Data(contentsOf: url))
    }
}

struct ProfileRule: Codable, Identifiable, Equatable {
    var id: String
    var name: String
    var profile: String
    var aliases: [String]
    var enabled: Bool = true
}

struct CaptureRegion: Codable, Equatable {
    var displayID: UInt32
    var x: Double
    var y: Double
    var width: Double
    var height: Double
    var screenX: Double
    var screenY: Double
    var screenWidth: Double
    var screenHeight: Double
}

struct AppSettings: Codable {
    var version = 1
    var interval: Double = 1.5
    var confirmations: Int = 2
    var threshold: Double = 0.86
    var region: CaptureRegion?
    var deviceID: String = ""
    var rules: [ProfileRule] = []
}

struct DeckDevice: Codable, Identifiable, Equatable {
    var id: String
    var name: String
    var type: Int
    var columns: Int? = nil
    var rows: Int? = nil
    var supportsProfileLayout: Bool {
        if type == 3 {
            guard let columns, let rows else { return false }
            return columns >= 5 && rows >= 3
        }
        return (columns ?? 5) >= 5 && (rows ?? 3) >= 3
    }
    var supported: Bool { type == 0 || type == 3 }
    var displayName: String { type == 3 ? "\(name) · Mobile" : name }

    func profileName(for logical: String) -> String {
        guard type == 3, logical.hasPrefix("profiles/") else { return logical }
        return "profiles/mobile-" + logical.dropFirst("profiles/".count)
    }

    func logicalProfileName(for bundled: String) -> String {
        guard type == 3, bundled.hasPrefix("profiles/mobile-") else { return bundled }
        return "profiles/" + bundled.dropFirst("profiles/mobile-".count)
    }
}

struct BridgeCommand: Codable {
    var id: String = UUID().uuidString
    var device: String
    var profile: String
    var createdAt: Double = Date().timeIntervalSince1970
    var kind: String = "switch"
}

struct BridgeStatus: Codable {
    var updatedAt: Double = Date().timeIntervalSince1970
    var connected = false
    var devices: [DeckDevice] = []
    var commandID: String = ""
    var commandState: String = "idle"
    var message: String = "Aguardando o Stream Deck."
    var activeProfiles: [String: String] = [:]
    var sessionID: String = UUID().uuidString
    var fresh: Bool { Date().timeIntervalSince1970 - updatedAt < 5 }
}

