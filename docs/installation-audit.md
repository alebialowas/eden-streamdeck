# Auditoria da migração Eden Deck — 13/10/2026

Repositório identificado: https://github.com/alebialowas/eden-streamdeck, privado conforme
consulta de leitura pelo conector GitHub. Checkout original em
`Documents/ChatGPT/Mudar Streamdeck leitura`; trabalho em cópia isolada.
Nenhuma instalação, preferência ou perfil ativo deste Mac foi substituído.
Nenhum AGENTS.md ou skill aplicável encontrado nos ancestrais do checkout.
Sessões protegidas não foram lidas.

## Referência e candidato final

Mac arm64, macOS 27.0.1; Eden Deck 1.0.0 (build 1), plugin 1.0.0.0;
Stream Deck 7.6.0 (23012). Plataforma: macOS 15.2+, Stream Deck 6.6+, arm64/x86_64.
Modelo comercial Stream Deck Mk.2, 15 teclas: modelo 20GBA9901 e VID/PID local
0x0FD9/0x0080, conforme https://docs.elgato.com/streamdeck/hid/stream-deck-classic/.
Não se presume compatibilidade de layout com outros modelos.

| Conteúdo | Perfis | Páginas | Ações | Textos | Imagens |
|---|---:|---:|---:|---:|---:|
| Operacionais, associados ao plugin | 30 | 67 | 411 | 337 | 51 |
| Eden original, com menu agregado | 1 | 41 | 451 | 336 | 52 |
| Total incluído | 31 | 108 | 862 | 673 | 103 |

O original conserva menus, navegação, hotkeys e imagens byte a byte. Uma entrada adicional
de hotkey mantém quatro slots com códigos NativeCode/VKeyCode -1, como na origem; ela pode
estar sem tecla atribuída. Sua eficácia é pendência de configuração/verificação, não
motivo para inventar teclas. O perfil alheio ao Eden fica excluído.

O original é instalado independentemente, sem registro de perfil do plugin ou regra de
OCR, e não é ativado automaticamente. O primeiro perfil operacional indicado na captura
final é Cavum. Faça sua importação nativa inicial e escolha-o manualmente no Stream Deck.
Preferências globais não são modificadas. Assim, o original fica disponível e os 30 perfis
operacionais continuam sendo os alvos da automação. Originais preexistentes no mesmo
dispositivo são preservados; duplicidade ou colisão impede a cópia, sem sobrescrita.

Intervalo atual 0,5 s, 2 confirmações, limiar 0,86, 30 regras/aliases portáveis.
Excluídos: UUID do dispositivo, região de captura, contas, credenciais, autorizações,
preferências globais, logs/status do bridge e perfis não Eden. Ações dependem apenas de
Eden e recursos nativos Elgato (texto, hotkey e navegação). Aplicativo de laudos em foco,
layout de teclado e hotkeys precisam de teste no destino.

## Privacidade e distribuição

Triagem local de todas as 673 ações de texto, nos dois conjuntos, não detectou CPF, datas,
telefones, emails, números longos ou campos preenchidos de paciente/nome/nascimento/
prontuário/registro. A expressão semelhante a nome próprio era Sela Túrcica, anatômica.
Os textos são consistentes com modelos genéricos de laudo, sem informação de paciente
identificável detectada. A triagem não certifica anonimização semântica de textos/imagens.
Nenhum texto de laudo ou identificador do dispositivo aparece nesta documentação.

O usuário autorizou especificamente código, instalador e perfis revisados, incluindo
modelos, ícones, regras e tempos, no repositório privado existente, com acesso preservado.
A publicação exige nova confirmação de privacidade imediatamente antes do envio. Não se
alteram permissões, contas ou acesso; não se faz force push ou merge. Capturas e pacotes
permanecem ignorados no Git; o pacote é um anexo de release do commit testado.

## Correções e validação

Captura explícita do estado instalado, incluindo o original quando solicitado, sem leitura
automática do home durante build/empacotamento. Triagem de ações/URLs/caminhos/credenciais,
referências e imagens; inventário SHA-256 verificado antes de instalação ou encerramento
de aplicativos. Backup/rollback e preservação de settings e perfis preexistentes.
ZIP versionado sem atributos estendidos, quarentena ou sidecars __MACOSX/._; ICNS gerado
diretamente a partir dos PNGs do projeto. Manifesto de release registra versão, commit,
checksum, modelos/arquiteturas e quantidade dos dois conjuntos de perfis.

Python: 12 testes descobertos, 11 executados com sucesso, 1 legado pulado
(`test_real_prepared_profiles`, dependente do relatório/backup do preparador antigo).
O teste de captura inclui o original, hotkey -1, ausência de ativação e exclusão de perfil
alheio. Swift: testes de instalação com backup, rollback, corrupção de payload, perfil
original independente, preservação de original personalizado, idempotência e colisão;
Matcher com 18 casos; OCR com 3 imagens sintéticas; bridge com 2 testes Python em loopback.
A suíte completa precisou executar fora do sandbox para OCR/socket, sem capturar tela real
ou alterar autorizações macOS.

Comparação direta: todas as 108 páginas e 103 imagens preservadas byte a byte; 862 ações.
Teste do payload real em home temporário: instalação dos 31 perfis após primeira
importação operacional simulada, dispositivo do destino, independência do original,
preservação de arquivos alheios, conteúdo de todas as páginas/imagens e repetição.
App, bridge e instalador efetivamente compilados para arm64 e x86_64; lipo confirma ambas
as slices e codesign verifica assinatura ad hoc. A reutilização de app/bridge em builds
subsequentes exige essas verificações; o instalador é sempre recompilado universal.

## Limites

Nenhum outro Mac físico foi testado. A importação nativa foi simulada nos testes e exige
aceite no destino. Selecionar dispositivo/região e autorizar gravação de tela é manual.
Abertura pode exigir Abrir Mesmo Assim pelos controles normais do macOS, pois não há
notarização. Não desative proteções. Teste OCR, troca de perfil, navegação do original e
inserção de textos/hotkeys no aplicativo de laudos antes de usar em produção.
