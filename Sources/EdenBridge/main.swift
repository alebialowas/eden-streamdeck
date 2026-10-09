import Foundation
import AppKit

// Stream Deck starts this executable and supplies its local WebSocket endpoint.
@MainActor final class Bridge {
    var socket: URLSessionWebSocketTask?
    var status = BridgeStatus()
    var pluginContext = ""
    var allowed: Set<String> = []
    var pending: BridgeCommand?
    var handled = ""
    var visibleMarkers: [String: String] = [:]
    var timer: Timer?

    func start() {
        do { try EdenPaths.prepare() } catch { exit(1) }
        let args = CommandLine.arguments
        func argument(_ name: String) -> String? {
            guard let i = args.firstIndex(of: name), i + 1 < args.count else { return nil }
            return args[i + 1]
        }
        guard let portText = argument("-port"), let port = Int(portText), (1...65535).contains(port),
              let context = argument("-pluginUUID"), let event = argument("-registerEvent"),
              let infoText = argument("-info"), let infoData = infoText.data(using: .utf8),
              let info = try? JSONSerialization.jsonObject(with: infoData) as? [String: Any] else { exit(2) }
        pluginContext = context
        let manifestURL = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent().appendingPathComponent("manifest.json")
        if let data = try? Data(contentsOf: manifestURL), let m = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let profiles = m["Profiles"] as? [[String: Any]] { allowed = Set(profiles.compactMap { $0["Name"] as? String }) }
        // Registration lists known devices; deviceDidConnect/Disconnect keep this current.
        status.devices = (info["devices"] as? [[String: Any]] ?? []).compactMap { d in
            guard let id = d["id"] as? String else { return nil }
            return DeckDevice(id: id, name: d["name"] as? String ?? "Stream Deck", type: d["type"] as? Int ?? -1)
        }.filter { $0.type == 0 }
        // Do not replay a leftover command after restarting the plugin.
        handled = (try? EdenPaths.read(BridgeCommand.self, at: EdenPaths.command))?.id ?? ""
        socket = URLSession.shared.webSocketTask(with: URL(string: "ws://127.0.0.1:\(port)")!)
        socket?.resume()
        Task {
            do {
                try await send(["event": event, "uuid": context])
                status.connected = true
                status.message = "Plugin conectado."
                persist()
                await receiveLoop()
            } catch { disconnect(error) }
        }
        timer = Timer.scheduledTimer(withTimeInterval: 0.3, repeats: true) { [weak self] _ in
            Task { @MainActor in await self?.poll() }
        }
    }

    func persist() {
        status.updatedAt = Date().timeIntervalSince1970
        try? EdenPaths.write(status, to: EdenPaths.status)
    }

    func send(_ object: [String: Any]) async throws {
        guard let socket else { throw NSError(domain: "EdenBridge", code: 1) }
        let data = try JSONSerialization.data(withJSONObject: object)
        try await socket.send(.string(String(decoding: data, as: UTF8.self)))
    }

    func disconnect(_ error: Error) {
        status.connected = false
        status.commandState = "error"
        status.message = "Conexão encerrada. Reinicie o Stream Deck. \(error.localizedDescription)"
        pending = nil
        persist()
        timer?.invalidate()
        // Exit so Stream Deck can restart the plugin rather than retain a stale bridge.
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { exit(1) }
    }

    func poll() async {
        guard status.connected else { return }
        if let cancellation = try? EdenPaths.read(BridgeCommand.self, at: EdenPaths.command),
           cancellation.kind == "cancel", cancellation.id != handled {
            handled = cancellation.id
            pending = nil
            status.commandID = cancellation.id
            status.commandState = "cancelled"
            status.message = "Leitura parada."
            persist(); return
        }
        if let pending, Date().timeIntervalSince1970 - pending.createdAt > 8 {
            status.commandState = "unconfirmed"
            status.message = "Troca enviada, mas o perfil não apareceu. Verifique a importação e o dispositivo."
            self.pending = nil
        }
        guard pending == nil,
              let command = try? EdenPaths.read(BridgeCommand.self, at: EdenPaths.command), command.id != handled else { persist(); return }
        handled = command.id
        status.commandID = command.id
        let age = Date().timeIntervalSince1970 - command.createdAt
        guard command.kind == "switch", age >= -1, age < 5, allowed.contains(command.profile), status.devices.contains(where: { $0.id == command.device }) else {
            status.commandState = "error"
            status.message = "Comando expirado, perfil desconhecido ou dispositivo indisponível."
            persist(); return
        }
        if visibleMarkers[command.device] == command.profile {
            status.commandState = "confirmed"
            status.message = "O perfil solicitado já está visível no Stream Deck."
            persist(); return
        }
        pending = command
        status.commandState = "sent"
        status.message = "Aguardando confirmação do perfil no Stream Deck."
        do {
            try await send(["event": "switchToProfile", "context": pluginContext,
                            "device": command.device, "payload": ["profile": command.profile, "page": 0]])
        } catch { disconnect(error) }
        persist()
    }

    func receiveLoop() async {
        do {
            while let socket {
                let message = try await socket.receive()
                let data: Data
                switch message {
                case .data(let d): data = d
                case .string(let s): data = Data(s.utf8)
                @unknown default: continue
                }
                guard let o = try JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
                handle(o)
            }
        } catch { disconnect(error) }
    }

    func handle(_ o: [String: Any]) {
        let device = o["device"] as? String ?? ""
        switch o["event"] as? String {
        case "deviceDidConnect", "deviceDidChange":
            if let d = o["deviceInfo"] as? [String: Any], let type = d["type"] as? Int, type == 0 {
                status.devices.removeAll { $0.id == device }
                status.devices.append(DeckDevice(id: device, name: d["name"] as? String ?? "Stream Deck", type: type))
            }
        case "deviceDidDisconnect":
            status.devices.removeAll { $0.id == device }
            status.activeProfiles.removeValue(forKey: device)
            visibleMarkers.removeValue(forKey: device)
        case "willDisappear":
            if o["action"] as? String == "com.alebialowas.edendeck.control" {
                visibleMarkers.removeValue(forKey: device)
            }
        case "willAppear":
            if o["action"] as? String == "com.alebialowas.edendeck.control",
               let payload = o["payload"] as? [String: Any], let settings = payload["settings"] as? [String: Any],
               let key = settings["profile"] as? String {
                let profile = "profiles/" + key
                status.activeProfiles[device] = profile
                visibleMarkers[device] = profile
                if let pending, pending.device == device, pending.profile == profile {
                    status.commandState = "confirmed"
                    status.message = "Perfil ativo confirmado pelo Stream Deck."
                    self.pending = nil
                }
            }
        case "keyDown":
            if o["action"] as? String == "com.alebialowas.edendeck.control" {
                let app = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Applications/Eden Deck.app")
                NSWorkspace.shared.openApplication(at: app, configuration: NSWorkspace.OpenConfiguration())
            }
        default: break
        }
        persist()
    }
}

MainActor.assumeIsolated {
    let bridge = Bridge()
    bridge.start()
    withExtendedLifetime(bridge) { RunLoop.main.run() }
}
