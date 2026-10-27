import SwiftUI
import AppKit

@MainActor final class AppModel: ObservableObject {
    @Published var settings = AppSettings()
    @Published var running = false
    @Published var busy = false
    @Published var status = "Selecione a área com o nome do exame para começar."
    @Published var lastText = ""
    @Published var preview: NSImage?
    @Published var matchName = "Aguardando leitura"
    @Published var bridge: BridgeStatus?
    @Published var lastConfirmed = "Nenhum nesta sessão"
    @Published var error: String?
    @Published var selectedTab = 0
    @Published var selectedRule: String?
    @Published var aliasDraft = ""
    @Published var testText = ""
    @Published var testResult = ""
    private var task: Task<Void, Never>?
    private var bridgeTimer: Timer?
    private var gate = StabilityGate()
    private var epoch = 0
    private var lastProfile: String?
    private var command: BridgeCommand?
    private var lastBridgeSession = ""
    private var selector = RegionSelector()
    private var settingsLoaded = true

    init() {
        do {
            try EdenPaths.prepare()
            if FileManager.default.fileExists(atPath: EdenPaths.settings.path) {
                settings = try EdenPaths.read(AppSettings.self, at: EdenPaths.settings)
                guard settings.version == 1 else { throw NSError(domain: "EdenDeck", code: 1, userInfo: [NSLocalizedDescriptionKey: "Versão de configuração não suportada."]) }
            } else if let bundled = Bundle.main.url(forResource: "rules", withExtension: "json") {
                settings.rules = try EdenPaths.read([ProfileRule].self, at: bundled)
            }
            settings.interval = min(30, max(0.5, settings.interval.isFinite ? settings.interval : 1.5))
            settings.confirmations = min(5, max(1, settings.confirmations))
            settings.threshold = min(1, max(0.8, settings.threshold.isFinite ? settings.threshold : 0.86))
        } catch {
            settingsLoaded = false
            self.error = "Não foi possível abrir a configuração. O arquivo foi preservado: \(error.localizedDescription)"
        }
        selectedRule = settings.rules.first?.id
        loadRule()
        refreshBridge()
        bridgeTimer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refreshBridge() }
        }
    }

    var bridgeReady: Bool { bridge?.connected == true && bridge?.fresh == true }
    var selectedDeviceAvailable: Bool { bridgeReady && (bridge?.devices.contains { $0.id == settings.deviceID } ?? false) }

    func save() {
        guard settingsLoaded else { return }
        do { try EdenPaths.write(settings, to: EdenPaths.settings) }
        catch { self.error = "Não foi possível salvar: \(error.localizedDescription)"; stop() }
    }

    func refreshBridge() {
        bridge = try? EdenPaths.read(BridgeStatus.self, at: EdenPaths.status)
        if let bridge, bridge.fresh, bridge.connected {
            if bridge.sessionID != lastBridgeSession {
                lastBridgeSession = bridge.sessionID
                lastProfile = nil; gate.reset()
            }
            if settings.deviceID.isEmpty && bridge.devices.count == 1 {
                settings.deviceID = bridge.devices[0].id; save()
            }
            if let command, bridge.commandID == command.id {
                if bridge.commandState == "confirmed" {
                    lastProfile = command.profile
                    lastConfirmed = settings.rules.first(where: { $0.profile == command.profile })?.name ?? command.profile
                    status = "Perfil \(lastConfirmed) confirmado no Stream Deck."
                    self.command = nil
                } else if ["error", "unconfirmed"].contains(bridge.commandState) {
                    self.command = nil
                    stop()
                    error = bridge.message
                }
            }
        }
        if let command, Date().timeIntervalSince1970 - command.createdAt > 10 {
            self.command = nil
            stop()
            error = "O plugin não confirmou a troca. Verifique se o Stream Deck está aberto e os perfis foram importados."
        }
        if running && !selectedDeviceAvailable {
            stop()
            error = "Conexão com o Stream Deck perdida. Reconecte o dispositivo e clique em Iniciar."
        }
    }

    func start() {
        guard settingsLoaded else { return }
        error = nil
        guard let region = settings.region else { error = "Selecione a área da tela primeiro."; return }
        guard selectedDeviceAvailable else { error = "Abra o Stream Deck, conclua a importação dos perfis e selecione o dispositivo."; return }
        guard CGPreflightScreenCaptureAccess() else {
            CGRequestScreenCaptureAccess()
            error = "Autorize o Eden Deck em Ajustes do Sistema → Privacidade e Segurança → Gravação de Tela. Depois reabra o aplicativo."
            return
        }
        do { _ = try ScreenReader.rectangle(region) } catch { self.error = error.localizedDescription; return }
        stop()
        running = true
        gate.reset(); lastProfile = nil
        status = "Lendo a região selecionada…"
        save()
        task = Task { [weak self] in
            while let self, !Task.isCancelled, self.running {
                await self.readOnce(automatic: true)
                if Task.isCancelled { break }
                try? await Task.sleep(for: .seconds(self.settings.interval))
            }
        }
    }

    func stop() {
        running = false
        epoch += 1
        task?.cancel(); task = nil
        gate.reset()
        command = nil
        status = "Leitura parada."
        // Expire any command still waiting to be consumed by the bridge.
        if FileManager.default.fileExists(atPath: EdenPaths.command.path) {
            try? EdenPaths.write(BridgeCommand(device: settings.deviceID, profile: "", kind: "cancel"), to: EdenPaths.command)
        }
    }

    func selectRegion() {
        stop()
        let mainWindow = NSApp.windows.first { $0.title == "Eden Deck" }
        mainWindow?.orderOut(nil)
        selector.select { [weak self] region in
            if let region {
                self?.settings.region = region
                self?.lastText = ""; self?.preview = nil
                self?.status = "Área salva. Use Testar leitura para conferir o texto."
                self?.save()
            }
            mainWindow?.makeKeyAndOrderFront(nil)
        }
    }

    func readOnce(automatic: Bool) async {
        guard !busy, let region = settings.region else { return }
        guard CGPreflightScreenCaptureAccess() else {
            CGRequestScreenCaptureAccess()
            error = "Permita a Gravação de Tela para o Eden Deck nos Ajustes do Sistema e reabra o aplicativo."
            return
        }
        busy = true
        let generation = epoch
        defer { busy = false }
        do {
            let reading = try await ScreenReader.read(region)
            guard generation == epoch, !Task.isCancelled else { return }
            lastText = reading.text
            preview = NSImage(cgImage: reading.image, size: .zero)
            let match = TextMatcher.match(reading.text, rules: settings.rules, threshold: settings.threshold)
            matchName = match.rule?.name ?? "Sem perfil seguro"
            status = match.reason
            if automatic && running {
                let stable = gate.observe(match.rule?.profile, required: settings.confirmations)
                if let rule = match.rule, stable, command == nil, rule.profile != lastProfile {
                    switchTo(rule)
                } else if let rule = match.rule, !stable {
                    status = "\(rule.name) · confirmação \(gate.count)/\(settings.confirmations)"
                }
            }
        } catch {
            guard generation == epoch else { return }
            if automatic { stop() }
            self.error = "Falha na leitura: \(error.localizedDescription)"
        }
    }

    func switchTo(_ rule: ProfileRule) {
        guard selectedDeviceAvailable, command == nil else {
            error = "Dispositivo indisponível ou troca anterior ainda pendente."; return
        }
        let next = BridgeCommand(device: settings.deviceID, profile: rule.profile)
        do {
            try EdenPaths.write(next, to: EdenPaths.command)
            command = next
            status = "Solicitando \(rule.name)…"
        } catch { self.error = "Não foi possível enviar a troca: \(error.localizedDescription)" }
    }

    func changeSettings() {
        stop(); lastProfile = nil; save()
    }

    func loadRule() {
        aliasDraft = settings.rules.first(where: { $0.id == selectedRule })?.aliases.joined(separator: "\n") ?? ""
    }

    func saveRule() {
        guard let index = settings.rules.firstIndex(where: { $0.id == selectedRule }) else { return }
        let aliases = aliasDraft.components(separatedBy: .newlines).map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
        guard !aliases.isEmpty else { error = "Inclua pelo menos um termo para esse perfil."; return }
        settings.rules[index].aliases = Array(NSOrderedSet(array: aliases)) as? [String] ?? aliases
        changeSettings()
        status = "Termos de \(settings.rules[index].name) salvos."
    }

    func testMatch() {
        testResult = TextMatcher.match(testText, rules: settings.rules, threshold: settings.threshold).reason
    }

    func openUpdates() {
        // Private repository authentication stays in the user's browser. Never use
        // /releases/latest here: that may be the Windows release.
        NSWorkspace.shared.open(URL(string: "https://github.com/alebialowas/eden-streamdeck/releases")!)
    }

    func openPermissions() {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")!)
    }
}

