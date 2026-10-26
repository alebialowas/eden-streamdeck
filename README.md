# Eden Deck

Aplicativo local para macOS que lê o nome de um exame numa área da tela e seleciona o perfil correspondente no Stream Deck. Inclui um conversor do perfil Eden para perfis independentes por segmento corporal.

**[Ver instaladores para Mac](https://github.com/alebialowas/eden-streamdeck/releases)** — escolha uma release de macOS e seu instalador em Assets (a release Latest pode ser Windows). Compatível com Intel e Apple Silicon; inclui os 30 perfis preparados. Como o repositório é privado, entre no GitHub com uma conta que tenha acesso. O Mac de destino não precisa de Codex ou Python.

## Atualização macOS 1.3.0 — Mobile e atualização sem desinstalar

Esta alteração acrescenta variantes próprias para Stream Deck Mobile (tipo 3), sem substituir os perfis do dispositivo físico (tipo 0) nem alterar a versão Windows. O comando continua passando pelo aplicativo Stream Deck no Mac, direcionado ao identificador do celular selecionado. As regras/aliases existentes permanecem os mesmos; o plugin seleciona a variante correta e só confirma a troca após o marcador aparecer no dispositivo solicitado.

**Mobile:** Stream Deck 7.0+ no Mac e layout de pelo menos **5 colunas × 3 linhas** no celular. Layouts menores não comportam os botões preservados; a versão gratuita de seis teclas não atende a esse conjunto. A partir do Stream Deck 7.0 o SDK informa o tamanho visual correto. Selecione o celular em Instalação e ajuda, ative um perfil e aceite a importação nativa. Faça essa primeira importação separadamente em cada família (físico/Mobile), depois use Concluir perfis. Nenhum dispositivo é escolhido arbitrariamente quando há mais de um. Dois dispositivos da mesma família com associações conflitantes exigem revisão manual.

**Atualizar por cima:** no menu do Eden Deck ou em Instalação e ajuda, use **Ver atualizações**. O botão abre as releases privadas no navegador (não instala nem consulta versões automaticamente). Entre com sua conta GitHub, escolha o pacote **macOS**, abra o instalador e clique em **Atualizar**. Não desinstale antes: o instalador preserva `settings.json` e perfis personalizados, faz backup do aplicativo/plugin e encerra/reabre os aplicativos para carregar a atualização. A leitura nunca inicia sozinha. Os pacotes continuam com assinatura local, sem notarização; não há token GitHub embutido ou alteração das proteções do macOS.

O build gera variantes `profiles/mobile-<segmento>` com identificadores próprios e modelo Mobile, preservando textos, imagens, posições e referências internas. As cópias físicas não são regravadas. A captura `snapshot_current.py` continua sendo da **família física**: não inclui personalizações feitas somente nas cópias Mobile; não a use como backup dessas edições. A atualização no mesmo Mac não substitui perfis já personalizados. O Eden original opcional permanece físico.

Verificação automatizada: testes de perfis sintéticos, associação por família, preservação/atualização e bridge simulada; workflow macOS compila aplicativo, plugin e instalador universais em runners Intel e Apple Silicon. Isso não substitui teste de importação e uso em um celular real nem OCR no aplicativo de laudos. Perfis pessoais não são incluídos nos testes/CI. Consulte os resultados do commit antes de considerar a compilação validada.

## O que está incluído

- 30 segmentos extraídos do Eden instalado, incluindo abdome, bacia, calcâneo, articulações, colunas e tórax.
- Pastas internas preservadas, incluindo Feminino/Masculino e suas páginas “Mais” na idade óssea, e Opacidades/Devices no tórax.
- Interface nativa com Iniciar/Parar, seleção visual da área em qualquer monitor, intervalo de leitura, número de confirmações, prévia e teste manual.
- Termos de correspondência editáveis por perfil, ativação manual e simulação com texto digitado.
- OCR local com ScreenCaptureKit e Apple Vision. Sem servidor remoto, modelo em nuvem ou dependência de Python durante o uso do aplicativo.
- Plugin nativo que recebe comandos locais e confirma a abertura do perfil pelo evento `willAppear` do Stream Deck.

## Requisitos

- macOS 15.2 ou posterior; o instalador universal atende Intel e Apple Silicon.
- Elgato Stream Deck 6.6 ou posterior e dispositivo padrão de 15 teclas (tipo 0).
- Para compilar: Command Line Tools da Apple (Swift) e Python 3.9 ou posterior.
- Perfil de origem chamado **Eden**, ou caminho explícito para seu diretório `.sdProfile`.

## Instalador para outro Mac

No Mac que tem os perfis preparados, execute:

```bash
python3 scripts/package_installer.py
```

Isso compila para Intel e Apple Silicon e cria `dist/EdenDeck-Instalador.dmg`. O pacote contém um instalador nativo, o aplicativo, o plugin e os perfis preparados. Se houver configurações locais do Eden Deck, inclui as regras e parâmetros de leitura, removendo a área de captura e o identificador do dispositivo. Configurações existentes no Mac de destino são preservadas.

Transfira o DMG para o outro Mac, abra-o e execute **Instalar Eden Deck**. O computador de destino precisa do macOS 15.2 ou posterior e do aplicativo Stream Deck 6.6 ou posterior, com dispositivo padrão de 15 teclas. Não precisa de Python, Swift, Codex, internet ou do perfil Eden de origem.

1. Clique em **Instalar**. O instalador encerra o Eden Deck e o Stream Deck, instala no usuário atual e reabre os aplicativos.
2. No Eden Deck, escolha o dispositivo e ative Abdome na aba **Correspondências**. Aceite a importação no Stream Deck.
3. Volte ao instalador e clique em **Concluir perfis**. Ele usa a associação da importação nativa e adiciona apenas perfis ausentes; perfis já personalizados são preservados.
4. Autorize a gravação de tela, selecione novamente a área do nome do exame e teste a leitura.

O aplicativo fica em `~/Applications/Eden Deck.app`, e os backups em `~/Library/Application Support/EdenDeck/Backups/`. A leitura continua dependendo de início manual.

O pacote usa assinatura local e não é notarizado pela Apple. Se o macOS bloquear a abertura, tente abrir e depois use **Ajustes do Sistema → Privacidade e Segurança → Abrir Mesmo Assim**. O DMG contém os perfis pessoais e modelos de laudo; é disponibilizado como anexo de uma release no repositório privado, separado do código-fonte.

## Preparar, testar e instalar

```bash
python3 scripts/prepare_profiles.py
bash scripts/build.sh
bash scripts/test.sh
python3 scripts/install.py --restart-stream-deck --open
```

O preparador apenas lê o Eden, cria um backup completo em `.local/backups/` e gera cópias em `.local/prepared/`. O instalador coloca o app em `~/Applications/Eden Deck.app` e o plugin em `~/Library/Application Support/com.elgato.StreamDeck/Plugins/com.alebialowas.edendeck.sdPlugin`. Instalações anteriores do próprio app/plugin recebem backup antes de serem substituídas. O Stream Deck é encerrado e reaberto para carregar o plugin.

Na primeira execução:

1. Se o Stream Deck pedir autorização para importar os perfis do plugin, aceite a importação.
2. Abra **Eden Deck**. Na aba **Instalação e ajuda**, selecione o dispositivo se houver mais de um.
3. Autorize **Eden Deck** em Ajustes do Sistema → Privacidade e Segurança → Gravação de Tela (ou Gravação de Tela e Áudio do Sistema). Reabra o app se o macOS solicitar.
4. Na aba **Leitura**, clique em **Selecionar área** e arraste somente sobre o nome do exame. `Esc` cancela a seleção.
5. Clique em **Testar leitura**, confira o texto e a correspondência, e então em **Iniciar**.

O intervalo padrão é 1,5 segundo **entre o término de uma leitura e o início da seguinte**, com duas leituras concordantes antes de trocar o perfil. Fechar a janela mantém o app na barra de menus; **Parar** interrompe a leitura e **Sair** encerra o aplicativo. A automação nunca começa sozinha ao abrir o app.

Se o encerramento do Stream Deck for cancelado, o instalador interrompe antes de alterar arquivos. Feche-o manualmente pelo menu Sair e repita a instalação. `python3 scripts/install.py --app-only --open` permite instalar apenas a interface enquanto o plugin aguarda a instalação.

Se a interface já estiver instalada, conclua somente o plugin com `python3 scripts/install.py --plugin-only --restart-stream-deck --open`. Esse modo mantém o Eden Deck aberto.

Quando o plugin é instalado diretamente na pasta, o Stream Deck pode deixar os perfis para importação na primeira ativação. Na aba **Correspondências**, selecione Abdome, clique em **Ativar perfil agora** e aceite a importação nativa. Se a confirmação levar mais de oito segundos, a primeira tentativa pode indicar timeout; clique novamente para confirmar depois da importação.

Para registrar todos os demais perfis de uma vez, encerre o Stream Deck e execute `python3 scripts/install_profiles.py --restart-stream-deck`. O utilitário exige que exista um perfil importado nativamente para confirmar a associação com o plugin e o dispositivo. Ele verifica as referências internas, salva um backup de ProfilesV3 e das preferências, e adiciona somente os perfis ausentes. Não substitui o Eden, o Mobilemed ou cópias já editadas.

## Correspondências e comportamento

As regras ficam em `~/Library/Application Support/EdenDeck/settings.json`, com permissões de acesso restritas ao usuário. A UI permite editar os termos (um por linha) e desabilitar regras. Salve antes de selecionar outra regra; o teste digitado utiliza as regras salvas.

O reconhecimento ignora acentos e caixa, compara palavras completas, aceita até um erro em palavras longas quando o limiar é atingido e prioriza expressões específicas contidas na leitura. Duas correspondências conflitantes, texto vazio ou baixa confiança mantêm o perfil atual. Por exemplo, “MÃO PARA IDADE ÓSSEA” seleciona Idade óssea, enquanto “TÓRAX E COLUNA LOMBAR” é ambíguo e não troca.

O app evita reenviar o mesmo perfil durante um exame, permitindo navegar em subpastas sem ser devolvido à raiz. Se você trocar manualmente para outro perfil durante o mesmo exame, a automação respeita essa escolha até o nome do exame mudar ou a leitura ser reiniciada. Ao parar, mantém o último perfil exibido.

Alterações de área, intervalo, dispositivo ou regras param a leitura. Mudança na posição/resolução do monitor exige selecionar novamente a área. Desconexão do dispositivo ou ausência de confirmação da troca interrompe a automação com uma mensagem; ela não fica tentando alternar indefinidamente.

## Organização dos perfis

O conversor inspeciona as páginas principais. Páginas de conteúdo, como Abdome e Tórax, viram perfis; páginas que funcionam como menus, como Articulações e Colunas, têm suas pastas imediatas convertidas. Descendentes dessas pastas continuam internos. Cada perfil novo é chamado **Eden · Nome do segmento** e permanece editável no Stream Deck.

Somente os controles de navegação da raiz são adaptados: Voltar à pasta, páginas anterior/seguinte e indicador de página não têm o mesmo sentido no perfil separado. Uma dessas posições recebe **Eden Controle**, que abre o aplicativo. Textos, atalhos, imagens e posições dos botões de conteúdo são preservados. O arquivo `.local/prepared/report.json` registra contagens e hashes dos arquivos gerados. O Eden original continua disponível.

O plugin precisa fornecer os perfis porque a API oficial da Elgato não permite que um plugin selecione perfis pessoais arbitrários. Para criar uma regra nova, edite os termos de um dos 30 perfis instalados. Para incluir novos perfis, atualize o Eden de origem e regenere o pacote; atualizações de perfis já personalizados devem ser revisadas no Stream Deck antes da reimportação.

## Privacidade e versionamento

Imagens e texto reconhecido ficam apenas em memória, para a prévia atual. Não há histórico de tela ou de exames. Os arquivos de comunicação local contêm somente identificadores de dispositivo/perfil, horários e estado da integração.

A captura exclui as próprias janelas do Eden Deck, evitando que o texto da prévia seja lido novamente. Outras janelas que cubram a região selecionada ainda podem interferir; mantenha o nome do exame visível.

O Git contém código, scripts, documentação e testes sintéticos. Backups, perfis pessoais, pacotes compilados e configurações de execução ficam fora do Git (`.local/`, `.build/`, `dist/`). Para reconstruir num outro Mac é necessário ter o perfil Eden; modelos de laudo não são publicados junto ao código.

## Verificação

`scripts/test.sh` cobre:

- Preservação de textos, atalhos, imagens e pastas em um perfil sintético, referências de navegação e detecção de origem inválida.
- Se a origem local existir: equivalência de todos os botões de texto entre Eden e os perfis gerados, quantidade de segmentos e integridade do backup.
- Correspondência de texto, palavras curtas, ruído, ambiguidade, regras desativadas e estabilidade entre leituras.
- OCR do Apple Vision em imagens sintéticas com nomes de exames.
- Registro WebSocket, envio e confirmação de troca, cancelamento, comandos expirados/desconhecidos e desconexão num servidor local simulado.

O teste automatizado não substitui a validação da área real selecionada e do dispositivo físico. O macOS precisa permitir acesso aos seus serviços gráficos; em ambientes isolados, `iconutil` ou Vision podem falhar apesar de os arquivos estarem corretos.

## Fontes técnicas

- [Elgato: perfis fornecidos por plugins](https://docs.elgato.com/streamdeck/sdk/guides/profiles/)
- [Elgato: WebSocket e switchToProfile](https://docs.elgato.com/streamdeck/sdk/references/websocket/plugin/)
- [Elgato: manifesto de plugins e perfis editáveis](https://docs.elgato.com/streamdeck/sdk/references/manifest/)
- [Apple: SCScreenshotManager](https://developer.apple.com/documentation/screencapturekit/scscreenshotmanager)
- [Apple: VNRecognizeTextRequest](https://developer.apple.com/documentation/vision/vnrecognizetextrequest)

## Reproduzir a instalação atual com segurança

Instalador completo 1.1.0: [release de migração](https://github.com/alebialowas/eden-streamdeck/releases/tag/v1.1.0-migration), acessível a quem já tem permissão no repositório privado.

O build não consulta mais automaticamente o perfil Eden nem as configurações do usuário.
Para capturar explicitamente os perfis Eden **atualmente instalados e associados ao plugin**:

```bash
python3 scripts/snapshot_current.py --include-original --output .local/prepared
python3 scripts/package_installer.py --settings .local/prepared/settings.json \
  --original-profile .local/prepared/original-profile \
  --initial-profile .local/prepared/initial-profile.json
```

Use um destino novo para cada captura; mova a captura anterior para outro diretório privado
antes de usar novamente `.local/prepared`. Feche o Stream Deck pelo menu Sair para uma
captura estável. A captura nunca encerra aplicativos ou altera a instalação de origem.
O pacote padrão é `dist/EdenDeck-Instalador-1.1.0.zip`. A opção `--format dmg` requer os serviços
de imagens de disco do macOS. `--skip-build` aceita apenas um build que contenha ambas
as arquiteturas e cuja assinatura local esteja válida.

A captura conserva páginas, pastas, posições, configurações das ações permitidas e imagens
PNG/JPEG/GIF/WebP dos 30 perfis Eden operacionais e, com `--include-original`, também
o perfil Eden original completo, com seu menu e navegação. Não refaz os perfis a partir do Eden original: assim,
as edições feitas nos perfis instalados são preservadas. Descarta associações ao dispositivo,
região de captura e metadados de instalação. Regras, aliases e tempos são portáveis;
a associação ao dispositivo é obtida por uma primeira importação nativa no Mac de destino.
O relatório privado `.local/prepared/snapshot-report.json` registra contagens e hashes.

A captura recusa ações externas, links simbólicos, referências quebradas, campos de
credenciais, URLs, emails e caminhos pessoais detectáveis. Essa triagem não certifica que
textos de laudo ou imagens estejam livres de dados pessoais: revise-os localmente antes de
compartilhar. `.local/`, `dist/` e os perfis são ignorados pelo Git. Não publique esses
arquivos em commits, releases ou anexos sem consentimento explícito para o conteúdo e o
destino. A assinatura local e os hashes conferem integridade, não autenticidade de origem.

O instalador confere todos os hashes antes de alterar arquivos ou encerrar aplicativos.
Ele preserva configurações existentes e perfis previamente instalados/editados; portanto,
um Mac que já tenha Eden pode manter diferenças intencionais. Perfis ausentes são
adicionados com backup e rollback. Repetir a conclusão dos perfis não cria duplicatas.
Aplicativo/plugin recebem backup em cada atualização; configurações existentes não são
substituídas. Não se copiam preferências globais do Stream Deck, contas, plugins de terceiros,
licenças, autorizações macOS ou perfis não associados ao Eden. O Eden original é instalado separadamente dos 30 perfis operacionais: não recebe regra
de OCR nem associação ao plugin. Ele fica disponível no seletor de perfis. Perfis Eden
preexistentes no mesmo dispositivo são preservados; duplicidade ou colisão exige revisão.
A captura registra o perfil operacional inicial (Cavum nesta referência), sem dispositivo
de origem; selecione-o manualmente após a importação. Preferências globais e a seleção
ativa do destino não são alteradas. A hotkey adicional do original conserva os quatro
slots com códigos -1; ela pode estar sem tecla atribuída. Revise-a no Stream Deck se
necessária, sem presumir que funcione nem inventar uma combinação de teclas.

Plataforma verificada nos arquivos: macOS 15.2+, Stream Deck 6.6+, arm64/x86_64,
modelo `20GBA9901` de 15 teclas. Outro modelo exige adaptação e teste de layout; o instalador
recusa a associação a um modelo diferente. No destino, instale/abra o Stream Deck,
importe o primeiro perfil conforme a janela do instalador, conclua os demais, selecione
novamente o dispositivo e a região da tela, autorize gravação de tela e teste OCR/troca de
perfil e inserção de texto no aplicativo de laudos usado. Hotkeys dependem do aplicativo,
foco e teclado de destino. Abertura de um pacote sem notarização pode exigir “Abrir Mesmo
Assim” pelos controles normais do macOS. Não desative proteções do sistema.

Para validar um pacote real sem alterar a instalação ativa:

```bash
swiftc -swift-version 5 -module-cache-path .build/cache \
  Sources/EdenInstaller/Installation.swift tests/InstallerPayloadTests.swift \
  -o .build/payload-tests
.build/payload-tests 'dist/Instalar Eden Deck.app/Contents/Resources/Payload'
```

Esse teste simula a associação obtida pela importação nativa, em um home temporário;
não substitui a validação em outro Mac físico nem o consentimento de importação no Stream Deck.

A release 1.1.0 inclui um instalador único versionado, manifesto com commit de origem e
SHA-256, além do arquivo de checksums. O ZIP não contém atributos estendidos ou sidecars
__MACOSX. A assinatura é local (ad hoc), sem notarização Apple.

