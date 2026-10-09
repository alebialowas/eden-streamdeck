# Arquitetura

```text
Eden original → prepare_profiles.py → backup + 30 arquivos .streamDeckProfile
                                             ↓
                           plugin EdenBridge + perfis fornecidos

Área selecionada → ScreenCaptureKit → Apple Vision → TextMatcher
                                                        ↓
                               confirmação em leituras consecutivas
                                                        ↓
                command.json → EdenBridge → WebSocket local do Stream Deck
                                                        ↓
                                 switchToProfile → evento willAppear
                                                        ↓
                         bridge-status.json → interface Eden Deck
```

## Componentes

- `Sources/Shared`: modelos Codable e correspondência sem dependências externas.
- `Sources/EdenDeck`: UI SwiftUI, seletor AppKit, captura/OCR e controle de execução.
- `Sources/EdenBridge`: executável iniciado pelo Stream Deck com porta, UUID de registro e informações dos dispositivos. A conexão usa somente `127.0.0.1`; a ponte não abre servidor.
- `scripts/prepare_profiles.py`: conversão de árvore V3, UUIDs determinísticos, cópia de recursos, backup e relatórios.
- `scripts/install.py`: instalação por usuário e backup das versões anteriores do próprio pacote.
- `scripts/install_profiles.py`: completa perfis V3 ausentes com o Stream Deck fechado, usando a associação de plugin/dispositivo observada em um perfil importado nativamente. Faz backup de ProfilesV3 e preferências e rejeita sobrescritas, arquivos com caminhos inseguros e referências quebradas.

## Invariantes

- O conversor não escreve no perfil de origem e rejeita destino sobreposto à origem.
- Cada perfil gerado tem uma página visível e conserva seus descendentes; o contêiner mantém também a página Default utilizada pelo formato V3.
- A raiz possui uma ação do plugin identificando o segmento. O evento `willAppear` dessa ação confirma que o Stream Deck apresentou o perfil solicitado, em vez de considerar o envio de WebSocket como sucesso.
- Um ID de comando só é processado uma vez por sessão. Comandos anteriores ao início do plugin não são reproduzidos. Comandos com mais de cinco segundos, destino desconhecido ou dispositivo ausente são rejeitados.
- Stop cancela o loop e invalida resultados OCR em andamento por uma geração (`epoch`). Também substitui comandos pendentes por cancelamento; uma troca já aceita pelo Stream Deck pode terminar, pois a API não oferece cancelamento de um evento já enviado.
- O timeout de confirmação é de oito segundos no plugin e dez no aplicativo. Falha deixa a leitura parada para intervenção do usuário.
- Captura e OCR são serializados. O trabalho de Vision ocorre fora da thread principal. Mudanças de monitor invalidam as coordenadas salvas.
- As configurações e a comunicação são gravadas atomicamente e com modo `0600`; a pasta tem modo `0700`. Capturas e texto OCR nunca são persistidos.

## Limites conhecidos

- A versão inicial suporta o dispositivo de 15 teclas encontrado no perfil Eden. Outro tamanho de dispositivo requer conversão do layout e ajuste de DeviceType.
- `RegistrationInfo.devices` inclui dispositivos conhecidos, que podem estar desligados. A confirmação de `willAppear` e o timeout protegem contra assumir sucesso nesses casos; eventos de conexão atualizam a lista.
- O evento da ação confirma a ativação no software Stream Deck. A verificação visual das teclas do hardware permanece parte do teste de aceitação pelo usuário.
- Navegação para pastas internas e mudança manual de perfil não causam reenvio contínuo do perfil reconhecido.
- Atualização do plugin não é um sincronizador bidirecional de alterações feitas no Eden e nas cópias. Preserve/exporte as cópias editadas antes de regenerar seus arquivos.
- A assinatura é ad hoc para uso local. Distribuição para outros usuários exigiria assinatura Developer ID e notarização.
