import Cocoa

final class InstallerDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow!
    var busy = false
    let status = NSTextField(wrappingLabelWithString: "Pronto para instalar. O Stream Deck deve estar instalado neste Mac.")
    var installation: Installation {
        Installation(home: FileManager.default.homeDirectoryForCurrentUser,
                     payload: Bundle.main.resourceURL!.appendingPathComponent("Payload"))
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 680, height: 600), styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        let isUpdate = FileManager.default.fileExists(atPath: installation.app.path)
        window.title = isUpdate ? "Atualizar Eden Deck" : "Instalar Eden Deck"
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 18
        stack.translatesAutoresizingMaskIntoConstraints = false
        let title = NSTextField(labelWithString: isUpdate ? "Atualizar Eden Deck no seu Mac" : "Eden Deck no seu Mac")
        title.font = .boldSystemFont(ofSize: 25)
        stack.addArrangedSubview(title)
        let initialName = ((try? installation.json(installation.payload.appendingPathComponent("initial-profile.json")))?["name"] as? String) ?? "Abdome"
        let steps = NSTextField(wrappingLabelWithString: "1. Instale o aplicativo e o plugin. Os aplicativos abertos serão encerrados; versões anteriores recebem backup.\n\n2. No Eden Deck, escolha o dispositivo. Em Correspondências, selecione \(initialName) e clique em Ativar perfil agora. Aceite a importação no Stream Deck.\n\n3. Volte aqui e clique em Concluir perfis para adicionar os perfis ausentes e o menu Eden original. O original físico ficará disponível sem ativação automática. Para usar também o Mobile, repita a importação inicial nesse dispositivo e conclua novamente.\n\n4. Autorize a gravação de tela, selecione a área do nome do exame e teste a leitura antes de iniciar.")
        steps.font = .systemFont(ofSize: 14)
        stack.addArrangedSubview(steps)
        let buttons = NSStackView()
        buttons.orientation = .horizontal
        for (title, action) in [(isUpdate ? "1. Atualizar" : "1. Instalar", #selector(install)), ("Abrir Eden Deck", #selector(openApp)), ("3. Concluir perfis", #selector(complete))] {
            buttons.addArrangedSubview(NSButton(title: title, target: self, action: action))
        }
        stack.addArrangedSubview(buttons)
        status.font = .systemFont(ofSize: 13)
        status.isSelectable = true
        stack.addArrangedSubview(status)
        let note = NSTextField(wrappingLabelWithString: "macOS 15.2 ou posterior · Stream Deck 6.6 ou posterior · Físico 15 teclas / Mobile 5 × 3\nNão é necessário desinstalar. Configurações existentes e perfis personalizados são preservados; app e plugin recebem backup.")
        note.textColor = .secondaryLabelColor
        note.font = .systemFont(ofSize: 12)
        stack.addArrangedSubview(note)
        window.contentView!.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor, constant: 28),
            stack.trailingAnchor.constraint(equalTo: window.contentView!.trailingAnchor, constant: -28),
            stack.topAnchor.constraint(equalTo: window.contentView!.topAnchor, constant: 28),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: window.contentView!.bottomAnchor, constant: -20)
        ])
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func deckURL() throws -> URL {
        guard let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.elgato.StreamDeck"),
              let bundle = Bundle(url: url), let version = bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String else {
            throw InstallFailure(message: "Instale primeiro o aplicativo Elgato Stream Deck e abra-o uma vez.")
        }
        guard version.compare("6.6", options: .numeric) != .orderedAscending else {
            throw InstallFailure(message: "Atualize o Stream Deck para a versão 6.6 ou posterior.")
        }
        return url
    }

    func closeApplications(_ ids: [String]) throws {
        let running = NSWorkspace.shared.runningApplications.filter { ids.contains($0.bundleIdentifier ?? "") }
        for app in running {
            guard app.terminate() else { throw InstallFailure(message: "Feche \(app.localizedName ?? "o aplicativo") pelo menu Sair e tente novamente.") }
        }
        let deadline = Date().addingTimeInterval(10)
        while running.contains(where: { !$0.isTerminated }) && Date() < deadline {
            RunLoop.current.run(until: Date().addingTimeInterval(0.1))
        }
        guard running.allSatisfy({ $0.isTerminated }) else {
            throw InstallFailure(message: "O encerramento não foi concluído. Feche o Eden Deck e o Stream Deck pelo menu Sair e tente novamente.")
        }
    }

    func open(_ url: URL) {
        NSWorkspace.shared.openApplication(at: url, configuration: NSWorkspace.OpenConfiguration()) { _, error in
            if let error { DispatchQueue.main.async { self.show(error) } }
        }
    }

    func show(_ error: Error) {
        status.stringValue = error.localizedDescription
        let alert = NSAlert()
        alert.messageText = "Não foi possível concluir"
        alert.informativeText = error.localizedDescription
        alert.runModal()
    }

    @objc func install() {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        do {
            let deck = try deckURL()
            try installation.validatePayload()
            try closeApplications(["com.elgato.StreamDeck", "com.alebialowas.edendeck.app"])
            defer { open(deck) }
            let backup = try installation.install()
            status.stringValue = "Aplicativo e plugin instalados/atualizados sem desinstalação. Backup: \(backup.path)\nAceite a importação no Stream Deck e depois conclua os perfis."
            open(installation.app)
        } catch { show(error) }
    }

    @objc func openApp() {
        guard FileManager.default.fileExists(atPath: installation.app.path) else {
            show(InstallFailure(message: "Clique primeiro em Instalar.")); return
        }
        open(installation.app)
    }

    @objc func complete() {
        guard !busy else { return }
        busy = true
        defer { busy = false }
        do {
            let deck = try deckURL()
            // Validate the native import before asking the applications to exit.
            _ = try installation.missingProfiles()
            try closeApplications(["com.elgato.StreamDeck", "com.alebialowas.edendeck.app"])
            defer { open(deck); open(installation.app) }
            let (count, backup) = try installation.completeProfiles()
            status.stringValue = count == 0 ? "Os perfis dos dispositivos já importados estão instalados. Selecione a área do exame e teste a leitura no Eden Deck." : "\(count) perfis adicionados. Backup: \(backup!.path)\nSelecione o perfil inicial indicado no Stream Deck, configure a área e teste a leitura. O menu Eden original é instalado somente no dispositivo físico."
        } catch { show(error) }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
let delegate = InstallerDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
let menu = NSMenu()
let item = NSMenuItem()
let submenu = NSMenu()
submenu.addItem(withTitle: "Sair do instalador", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
item.submenu = submenu
menu.addItem(item)
app.mainMenu = menu
app.run()

