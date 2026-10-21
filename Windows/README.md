# Eden Deck para Windows — 1.2.0 preview

Portabilidade em desenvolvimento, com distribuição exclusivamente no repositório privado. Windows x64 10 build 19041 ou posterior, Stream Deck 6.6+, Stream Deck Mk.2 de 15 teclas (20GBA9901). Runtime .NET incluído. A versão macOS permanece independente.

## Instalar e configurar

1. Baixe `EdenDeck-Windows-Setup-1.2.0-preview.exe`, o manifesto e `SHA256SUMS.txt` na release Windows. Confira com `Get-FileHash .\EdenDeck-Windows-Setup-1.2.0-preview.exe -Algorithm SHA256`. O hash precisa coincidir com os dois arquivos.
2. Execute o instalador pelo usuário que usará o Stream Deck. Não requer administrador. O binário não tem assinatura comercial; não desative proteções do Windows.
3. Instale/abra o software oficial Elgato Stream Deck. Encerre-o pelo ícone da bandeja. Abra Eden Deck e clique em **Instalar integração / importar Cavum**. Nenhuma configuração ativa é lida do Mac.
4. Abra Stream Deck e aceite o perfil Cavum fornecido pelo plugin. Se o prompt não surgir, arraste a ação **Abrir Eden Deck** para uma tecla e use **Ativar perfil selecionado** em Eden Deck para solicitar Cavum; o Stream Deck deverá oferecer a importação. Selecione o dispositivo na interface.
5. Encerre Stream Deck pela bandeja; clique em **Concluir perfis**; reabra Stream Deck. A instalação exige a associação nativa do Cavum ao plugin e dispositivo, adiciona apenas perfis ausentes e aborta em conflitos. Selecione Cavum manualmente. O menu Eden original é instalado separadamente, sem ativação automática.
6. O modelo de OCR português está incluído e funciona offline. Escolha monitor/dispositivo, selecione a região apenas do nome do exame e use **Testar leitura**. Então clique em **Iniciar**. **Parar** invalida leituras em curso e comandos pendentes; uma troca já aceita pelo Stream Deck pode terminar.
7. Faça a aceitação abaixo em um editor com dados sintéticos. A inserção continua usando as ações nativas de texto do Stream Deck; o foco deve estar no aplicativo de destino.

## Paridade e evidências

| Recurso | Windows | Evidência / limite |
|---|---|---|
| 31 perfis, 108 páginas, 862 ações, 103 imagens | Incluídos no payload convertido | Conversão recusa divergências; origem é ZIP publicado fixado por SHA-256 |
| 673 ações de texto, com opção Enter e digitação/colar | Configurações preservadas | Comparação dos objetos e imagens; inserção real depende do Stream Deck e aplicativo Windows |
| 39 pastas + 39 retornos, 7 próximas + 7 anteriores, 6 indicadores | Ações nativas preservadas | UUIDs e referências conservados; requer teste de navegação no hardware |
| 61 ações de atalho | Preservadas sem atribuição | Todas têm códigos `-1` na origem; relatório enumera perfil/página/tecla. Não foram inventadas combinações |
| Reconhecimento português, ambiguidades, termos específicos e confirmação consecutiva | Implementado | Port do matcher; teste por texto livre na interface e testes sintéticos do executável |
| Captura e OCR local | Implementado com captura Win32 e Tesseract 5.2 com modelo português offline | Prévia em memória, nenhuma captura/texto OCR persistido; modelo português incluído; validação em tela Windows real pendente |
| Seleção de monitor/região | Implementada, coordenadas físicas PerMonitorV2 | Mudança no layout invalida região; região deve caber num monitor |
| Regras/aliases, habilitar perfil, tempos e dispositivo | Editáveis e salvos no usuário Windows | `%LOCALAPPDATA%\EdenDeck\settings.json`; preservado em atualizações |
| Bridge Stream Deck | Cliente WebSocket em loopback, registro SDK, comando com prazo, confirmação willAppear | Executável Windows testado contra par WebSocket em loopback; conexão real Elgato e confirmação física ainda pendentes |
| Instalação/desinstalação do app | Inno Setup por usuário | CI prevê instalação silenciosa, execução do autoteste instalado e desinstalação |
| Perfis e integração | Instalação separada com backup e rollback dos diretórios adicionados | Importação nativa Windows não validada; não sobrescreve perfis preexistentes |

O inventário de dados não prova equivalência funcional. Esta versão só deve ser tratada como preview até a aceitação física abaixo. Os 61 atalhos indefinidos já existiam no payload da release macOS; a nota antiga que menciona um atalho não representa a contagem completa das cópias operacionais.

## Aceitação em Windows com Stream Deck físico

- Instalar em conta sem Eden; conferir app, atalho e remoção em Aplicativos instalados.
- Aceitar Cavum nativamente; concluir os demais perfis; conferir 30 perfis operacionais e Eden original, sem perda de perfis alheios.
- Selecionar Mk.2 conectado; testar troca manual, willAppear e teclas físicas; desconectar o aparelho e verificar parada.
- Testar nome simples, acentos, frase específica, dois exames ambíguos, texto ilegível; conferir confirmações consecutivas e ausência de repetição ao navegar manualmente.
- Parar durante OCR/troca; reiniciar plugin e confirmar que comando antigo não é reproduzido.
- Testar monitores com DPI diferentes e mudança de layout; selecionar nova região quando necessário.
- Em editor vazio, testar textos Unicode, Enter, modo digitação/colar, todas as pastas/páginas. Configurar os atalhos indefinidos somente após identificar a função desejada no aplicativo Windows.
- Atualizar/reinstalar com perfis editados e conferir preservação e backups.

## Desinstalar e recuperar

Desinstale Eden Deck em **Configurações → Aplicativos**. O desinstalador remove app/atalhos e preserva suas configurações, perfis importados e integração para evitar apagar edições. Para remoção completa, encerre Stream Deck, remova o plugin Eden em sua interface e os perfis Eden desejados; opcionalmente arquive/remova `%LOCALAPPDATA%\EdenDeck`. Não remova a pasta completa do Stream Deck.

A integração está em `%APPDATA%\Elgato\StreamDeck\Plugins\com.alebialowas.edendeck.sdPlugin`. Backups de plugin/perfis ficam em `%LOCALAPPDATA%\EdenDeck\backups`. Para restaurar, feche Stream Deck e arquive a situação atual antes de recuperar somente os diretórios Eden correspondentes; os backups completos de ProfilesV3 são para recuperação explícita, não são restaurados automaticamente sobre edições posteriores.

## Build reprodutível

`Windows/build.ps1` requer Windows, .NET SDK 8, Python 3 e Inno Setup 6. Coloque o ZIP macOS original em `.local/macos-release/EdenDeck-Instalador-1.1.0.zip`. O script valida hash e integridade interna, gera payload, publica executável x64 autocontido, executa autotestes e smoke test de instalar/desinstalar. Não execute em conta que já tenha instalação Eden: o smoke test recusa esse cenário. O CI usa runner Windows 2022 e token temporário somente de leitura para baixar a origem privada. A publicação usa `python Windows/publish_release.py --run-id ID`, com credencial proprietária `gh` já existente, sem alterar permissões ou criar segredos. O publicador exige CI aprovado e branch/manifesto no mesmo commit, verifica os hashes, publica prerelease e baixa os cinco anexos novamente para comparação. Nenhum serviço foi comprado.

Especificações: [manifesto Elgato](https://docs.elgato.com/streamdeck/sdk/references/manifest), [perfis Elgato](https://docs.elgato.com/streamdeck/sdk/guides/profiles/), [Tesseract](https://github.com/charlesw/tesseract).
