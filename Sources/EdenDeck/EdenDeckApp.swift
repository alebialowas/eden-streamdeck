import SwiftUI

#if !UI_PREVIEW
@main struct EdenDeckApp: App {
    @StateObject private var model = AppModel()
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate

    var body: some Scene {
        Window("Eden Deck", id: "main") {
            ContentView(model: model)
                .onReceive(NotificationCenter.default.publisher(for: NSApplication.willTerminateNotification)) { _ in model.stop() }
        }
        .defaultSize(width: 960, height: 740)
        .windowResizability(.contentMinSize)
        MenuBarExtra("Eden Deck", systemImage: model.running ? "viewfinder.circle.fill" : "viewfinder.circle") {
            Text(model.running ? "Leitura ativa" : "Leitura parada")
            Button(model.running ? "Parar leitura" : "Iniciar leitura") { model.running ? model.stop() : model.start() }
            Button("Abrir controles") {
                NSApp.activate(ignoringOtherApps: true)
                NSApp.windows.first(where: { $0.title == "Eden Deck" })?.makeKeyAndOrderFront(nil)
            }
            Divider()
            Button("Ver atualizações…") { model.openUpdates() }
            Button("Sair do Eden Deck") { model.stop(); NSApp.terminate(nil) }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        sender.windows.first(where: { $0.title == "Eden Deck" })?.makeKeyAndOrderFront(nil)
        return true
    }
}
#endif

struct ContentView: View {
    @ObservedObject var model: AppModel
    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 14) {
                Image(systemName: "square.grid.3x3.fill").font(.system(size: 34)).foregroundStyle(.mint)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Eden Deck").font(.system(size: 25, weight: .semibold))
                    Text("O perfil certo, a partir do nome do exame.").foregroundStyle(.secondary)
                }
                Spacer()
                Label(model.running ? "Leitura ativa" : "Parado", systemImage: "circle.fill")
                    .font(.callout.weight(.medium)).foregroundStyle(model.running ? Color.green : .secondary)
            }.padding(24)
            Divider()
            Picker("Seção", selection: $model.selectedTab) {
                Text("Leitura").tag(0)
                Text("Correspondências").tag(1)
                Text("Instalação e ajuda").tag(2)
            }.pickerStyle(.segmented).labelsHidden().padding(.horizontal, 24).padding(.top, 16)
            Group {
                switch model.selectedTab {
                case 1: mappings
                case 2: setup
                default: monitor
                }
            }.padding(16).frame(maxWidth: .infinity, maxHeight: .infinity)
            if let error = model.error {
                HStack(alignment: .top) {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    Text(error).font(.callout).textSelection(.enabled)
                    Spacer()
                    Button { model.error = nil } label: { Image(systemName: "xmark") }.buttonStyle(.plain)
                }.padding(14).background(Color.orange.opacity(0.10))
            }
            HStack {
                Image(systemName: "lock.shield")
                Text("OCR no Mac · imagens e textos não são gravados · início sempre manual")
                Spacer()
                Text("\(model.settings.rules.count) perfis").monospacedDigit()
            }.font(.caption).foregroundStyle(.secondary).padding(.horizontal, 24).padding(.vertical, 12)
        }.frame(minWidth: 850, minHeight: 700)
    }

    private var monitor: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                HStack(alignment: .top, spacing: 16) {
                    GroupBox {
                        VStack(alignment: .leading, spacing: 12) {
                            Label("Área da tela", systemImage: "rectangle.dashed").font(.headline)
                            if let r = model.settings.region {
                                Text("\(Int(r.width)) × \(Int(r.height)) pontos").font(.title2.monospacedDigit())
                                Text("Posição: \(Int(r.x)), \(Int(r.y))").font(.caption).foregroundStyle(.secondary)
                            } else { Text("Nenhuma área selecionada").foregroundStyle(.secondary) }
                            Text("Selecione somente o nome do exame para evitar correspondências ambíguas.")
                                .font(.callout).foregroundStyle(.secondary)
                            HStack {
                                Button("Selecionar área…", action: model.selectRegion)
                                Button("Testar leitura") { Task { await model.readOnce(automatic: false) } }
                                    .disabled(model.busy || model.settings.region == nil || model.running)
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading).padding(8)
                    }
                    GroupBox {
                        VStack(alignment: .leading, spacing: 12) {
                            Label("Automação", systemImage: "arrow.triangle.2.circlepath").font(.headline)
                            HStack {
                                Text("Intervalo")
                                Slider(value: $model.settings.interval, in: 0.5...10, step: 0.5) { editing in if !editing { model.changeSettings() } }
                                Text(String(format: "%.1f s", model.settings.interval)).monospacedDigit().frame(width: 42)
                            }
                            Stepper("Confirmar em \(model.settings.confirmations) leituras", value: $model.settings.confirmations, in: 1...5)
                                .onChange(of: model.settings.confirmations) { _, _ in model.changeSettings() }
                            HStack {
                                Button(model.running ? "Parar" : "Iniciar") { model.running ? model.stop() : model.start() }
                                    .buttonStyle(.borderedProminent).tint(model.running ? .orange : .green)
                                    .keyboardShortcut(.return, modifiers: [.command])
                                if model.busy { ProgressView().controlSize(.small) }
                                Text(model.bridgeReady ? "Plugin conectado" : "Plugin desconectado")
                                    .font(.caption).foregroundStyle(model.bridgeReady ? .green : .secondary)
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading).padding(8)
                    }
                }
                GroupBox {
                    HStack {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("CORRESPONDÊNCIA").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                            Text(model.matchName).font(.title2.weight(.semibold))
                            Text(model.status).font(.callout).foregroundStyle(.secondary).textSelection(.enabled)
                        }
                        Spacer()
                        VStack(alignment: .trailing, spacing: 6) {
                            Text("ÚLTIMA TROCA CONFIRMADA").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                            Text(model.lastConfirmed).font(.headline)
                        }
                    }.padding(12).frame(maxWidth: .infinity, alignment: .leading)
                }
                HStack(alignment: .top, spacing: 16) {
                    GroupBox("Texto reconhecido") {
                        ScrollView { Text(model.lastText.isEmpty ? "O texto da próxima leitura aparecerá aqui." : model.lastText)
                            .font(.system(.body, design: .monospaced)).textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .topLeading) }.padding(8).frame(height: 130)
                    }
                    GroupBox("Prévia da área selecionada") {
                        if let image = model.preview {
                            Image(nsImage: image).resizable().scaledToFit().frame(maxWidth: .infinity).frame(height: 146)
                        } else {
                            ContentUnavailableView("Sem captura", systemImage: "viewfinder", description: Text("Use Testar leitura."))
                                .frame(maxWidth: .infinity).frame(height: 146)
                        }
                    }
                }
            }.padding(8)
        }
    }

    private var mappings: some View {
        HStack(alignment: .top, spacing: 18) {
            List(model.settings.rules, selection: $model.selectedRule) { rule in
                HStack { Text(rule.name); Spacer(); if !rule.enabled { Image(systemName: "pause.circle").foregroundStyle(.secondary) } }.tag(rule.id)
            }.frame(width: 210).onChange(of: model.selectedRule) { _, _ in model.loadRule() }
            VStack(alignment: .leading, spacing: 14) {
                if let index = model.settings.rules.firstIndex(where: { $0.id == model.selectedRule }) {
                    HStack {
                        Text(model.settings.rules[index].name).font(.title2.weight(.semibold))
                        Spacer()
                        Toggle("Ativo", isOn: $model.settings.rules[index].enabled)
                            .onChange(of: model.settings.rules[index].enabled) { _, _ in model.changeSettings() }
                    }
                    Text("Termos que selecionam este perfil, um por linha. Acentos e maiúsculas são ignorados.").foregroundStyle(.secondary)
                    TextEditor(text: $model.aliasDraft).font(.system(.body, design: .monospaced))
                        .padding(5).frame(minHeight: 130, maxHeight: 190).overlay(RoundedRectangle(cornerRadius: 5).stroke(.quaternary))
                    HStack {
                        Button("Salvar termos", action: model.saveRule).buttonStyle(.borderedProminent)
                        Button("Ativar perfil agora") {
                            model.stop(); model.switchTo(model.settings.rules[index])
                        }.disabled(!model.selectedDeviceAvailable)
                    }
                }
                Divider()
                Text("Simular correspondência").font(.headline)
                TextField("Ex.: RX CALCÂNEO DIREITO", text: $model.testText).textFieldStyle(.roundedBorder).onSubmit(model.testMatch)
                Button("Testar texto", action: model.testMatch)
                Text(model.testResult).font(.callout).foregroundStyle(.secondary).textSelection(.enabled)
                Spacer()
            }.padding(.vertical, 12).padding(.trailing, 12)
        }
    }

    private var setup: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                GroupBox("Dispositivo") {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(model.bridgeReady ? "Integração conectada ao Stream Deck." : "Abra o Stream Deck e aceite a importação dos perfis Eden.")
                        Picker("Stream Deck", selection: $model.settings.deviceID) {
                            Text("Selecione…").tag("")
                            if !model.settings.deviceID.isEmpty && !(model.bridge?.devices.contains { $0.id == model.settings.deviceID } ?? false) {
                                Text("Dispositivo salvo (indisponível)").tag(model.settings.deviceID)
                            }
                            ForEach(model.bridge?.devices ?? []) { device in Text(device.displayName).tag(device.id) }
                        }.onChange(of: model.settings.deviceID) { _, _ in model.changeSettings() }
                        Text("Use Stream Deck 7.0 ou posterior no Mac. No celular, conecte o Stream Deck Mobile a este Mac e use um layout de pelo menos 5 colunas × 3 linhas (15 teclas). Importe os perfis Mobile; os perfis físicos são mantidos separados.")
                            .font(.caption).foregroundStyle(.secondary)
                        Button("Ver atualizações para Mac…") { model.openUpdates() }
                        Text("Baixe o instalador da versão para macOS na página do GitHub e abra-o para atualizar por cima: não desinstale o Eden Deck. Configurações e perfis personalizados são preservados. A versão marcada Latest pode ser a de Windows. O login permanece no navegador; este botão não instala nem verifica versões automaticamente.")
                            .font(.caption).foregroundStyle(.secondary)
                        Button("Abrir Stream Deck") {
                            NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: "/Applications/Elgato Stream Deck.app"), configuration: NSWorkspace.OpenConfiguration())
                        }
                    }.padding(10).frame(maxWidth: .infinity, alignment: .leading)
                }
                GroupBox("Leitura e permissões") {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("1. Autorize a gravação de tela para o Eden Deck nos Ajustes do Sistema.")
                        Text("2. Na aba Leitura, selecione a região onde aparece o nome do exame.")
                        Text("3. Use Testar leitura, confira o resultado e clique em Iniciar.")
                        Button("Abrir permissão de tela", action: model.openPermissions)
                        Text("A captura e o reconhecimento são locais, usando ScreenCaptureKit e Apple Vision. Apenas a área selecionada é processada. O app não salva imagens nem o texto lido.").foregroundStyle(.secondary)
                    }.padding(10).frame(maxWidth: .infinity, alignment: .leading)
                }
                GroupBox("Comportamento") {
                    VStack(alignment: .leading, spacing: 9) {
                        Text("• Sem texto ou com dois segmentos possíveis: mantém o perfil atual.")
                        Text("• Ao entrar numa subpasta: não volta à raiz enquanto o exame continuar igual.")
                        Text("• Mudanças na área, regras ou intervalo param a leitura; clique em Iniciar para aplicar.")
                        Text("• Fechar a janela mantém o controle na barra de menus. Sair encerra a leitura.")
                        Text("• Eden original preservado; os novos perfis são cópias editáveis no Stream Deck.")
                    }.padding(10).frame(maxWidth: .infinity, alignment: .leading)
                }
            }.padding(10)
        }
    }
}

