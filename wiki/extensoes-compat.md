# Extensões de outros editores

O Codis importa o que extensões de outros editores *declaram*: temas de cores, snippets, linguagens e gramáticas. Cada editor tem seu formato, e todos são traduzidos para o mesmo modelo interno (`Extension`), então um tema do Sublime, do JetBrains ou do Emacs aparece no seletor de temas como qualquer outro.

> **Por padrão, o código das extensões não é executado.** A importação só lê dados. Extensões do VS Code (JavaScript) e plugins do Sublime Text (Python) podem ter o código executado em um runtime externo, mas só depois de duas confirmações expressas: veja [Executar o código de extensões](#executar-o-código-de-extensões-opcional). O código dos demais formatos (Java, Elisp, WASM, Lua, Vimscript) nunca roda e aparece na lista **Não suportado**. Plugins do Codis, que são Python, continuam sendo o caminho para comportamento novo: veja [Plugins](plugins.md).

## O que funciona

| Origem | Instala de | Temas | Snippets | Linguagens |
|--------|-----------|-------|----------|------------|
| **VS Code** | pasta, `.vsix` | `colors` e `tokenColors`, com `include` | arquivos de snippets, `prefix` em lista, variáveis | extensões de arquivo, comentários, colchetes, **gramática TextMate** |
| **Zed** | pasta (`extension.toml`) | famílias de temas | `snippets/*.json` | `languages/*/config.toml` e palavras de `highlights.scm` |
| **Vim/Neovim** | `.vim`, `.lua`, pasta com `colors/` | esquemas com cores literais | - | - |
| **Sublime Text / TextMate** | pasta, `.sublime-package`, `.zip`, arquivos avulsos | `.sublime-color-scheme` (variáveis, `color()`) e `.tmTheme` | `.sublime-snippet`, `.tmSnippet`, `.sublime-completions` | `.sublime-syntax`, `.tmLanguage`, comentários de `.tmPreferences` |
| **JetBrains** (IntelliJ IDEA, PyCharm, WebStorm, CLion, Rider...) | `.jar`, `.zip`, pasta, `.icls`, `.theme.json` | esquemas `.icls` e temas `.theme.json` | live templates (`templates/*.xml`) | tipos de arquivo do `plugin.xml`, gramáticas TextMate embutidas |
| **Eclipse** | `.jar`, `.zip`, pasta, `.xml` | Eclipse Color Theme (`<colorTheme>`) | templates de código (`<templates>`) | gramáticas e tipos de conteúdo do TM4E |
| **Emacs** | pasta, `.tar`, `.el` | temas `deftheme` (`custom-theme-set-faces`) | yasnippet (arquivos e `yas-define-snippets`) | modos com `auto-mode-alist` e listas de palavras-chave |
| **Pulsar / Atom** | pasta | temas de sintaxe e de interface em LESS | `snippets/*.cson` e `.json` | `grammars/*.cson` e `.json`, comentários de `settings/` |
| **Brackets / CodeMirror** | pasta, `.css`, `.less` | temas `.cm-s-*` | - | `defineLanguage(...)` lido como texto |
| **IDLE** | `config-highlight.cfg` | temas de realce | - | - |
| **Thonny** | pasta de plugin | `add_syntax_theme(...)` com dicionários literais | - | - |
| **Notepad++** | pasta, `.xml` | temas (`<WidgetStyle>` e `<WordsStyle>`) | - | linguagens definidas pelo usuário (`<UserLang>`) |
| **Geany** | pasta, `.conf` | `colorschemes/*.conf` (com cores e estilos nomeados) | - | `filetypes.*` (extensões, comentários, palavras-chave) |
| **Kate / KDE** | pasta, `.theme`, `.json`, `.xml` | temas `.theme` (JSON) | - | sintaxes (listas de palavras e comentários) |
| **GtkSourceView** (gedit, Mousepad) | pasta, `.xml`, `.lang` | esquemas de estilo | - | `.lang` (palavras-chave e comentários) |
| **Helix** | pasta, `.toml` | temas com `[palette]` | - | - |
| **Base16 / Tinted Theming** | pasta, `.yaml`, `.json`, `.toml` | os 16 `baseNN` | - | - |
| **micro** | pasta, `.micro`, `.yaml` | `colorschemes/*.micro` | - | `syntax/*.yaml` |
| **GNU nano** | pasta, `.nanorc` | - | - | `syntax` e `color` (o papel é deduzido do regex) |
| **Qualquer outro** | pasta, arquivo avulso | leitura heurística de cores (veja abaixo) | - | - |

Pacotes de snippets como o `friendly-snippets` do Neovim funcionam, porque usam o mesmo formato do VS Code. Plugins do PyCharm e dos demais IDEs da JetBrains seguem o formato do JetBrains.

## Como usar

Menu **Plugins → Extensões de outros editores...**

- **Instalar de arquivo...**: pacotes (`.vsix`, `.zip`, `.jar`, `.sublime-package`, `.tar`) ou arquivos avulsos de tema, esquema de cores e snippets (`.tmTheme`, `.sublime-color-scheme`, `.icls`, `.theme.json`, `.el`, `.css`, `.vim`, `.lua` e outros).
- **Instalar de pasta...**: a pasta de uma extensão de qualquer um dos formatos acima. O Codis reconhece o formato pelo conteúdo.
- **Buscar na internet...**: pesquisa em vários catálogos de uma vez (veja a seção abaixo) e instala com duplo clique. A rede só é usada quando você pede, e o download é limitado em tamanho e restrito a esse domínio.

Ativar, desativar e remover são feitos no mesmo diálogo. Desativar desfaz tudo o que a extensão registrou, sem reiniciar. Os temas importados aparecem em **Exibir → Temas** e no seletor de temas; para trocar de tema, use o seletor (botão **Abrir seletor de temas** no diálogo).

As extensões ficam em `~/.codis/extensions/`, uma pasta por extensão. O estado ligado/desligado fica em `state.json` nessa pasta.

## Formatos que o Codis não conhece

Quando nenhum leitor reconhece a pasta, ou quando um leitor reconhece o formato mas não acha nada (um tema do Vim montado só por funções, por exemplo), entra a **leitura heurística**. Ela procura cores escritas por extenso (`#rrggbb`, `0xrrggbb`, `rgb()`, `"rrggbb"` entre aspas) e deduz o papel de cada uma pelo nome que está ao lado: o atributo XML, a chave, a variável ou o grupo de realce (`keyword`, `comment`, `background`, `fgColor`...). Só vira tema se achar fundo, texto e pelo menos três cores de sintaxe e se o texto tiver contraste suficiente com o fundo. É uma aproximação, e o resultado sempre vem com o aviso "confira as cores". Ela não lê gramáticas nem snippets de formatos desconhecidos.

Temas cujas cores só existem depois de executar código (funções do Vim script, Lua que calcula a paleta, macros do Elisp) continuam fora do alcance: o Codis não executa esse código para ler um tema.

## Como cada formato é lido

- **Sublime:** `var(nome)`, `color(... alpha(0.5))` e `l(+10%)` são resolvidos. `.sublime-syntax` passa por um leitor de YAML próprio, e regras com `push` e `pop` viram trechos delimitados. Sintaxes que estendem outras só valem pelas regras próprias.
- **JetBrains:** o `.theme.json` pega as cores de interface e, se aponta um `editorScheme`, as de realce vêm do `.icls`. Variáveis de live template (`$VAR$`) viram campos numerados, e `$END$` vira o cursor final. O código Java/Kotlin do plugin não roda.
- **Emacs:** o Elisp é *lido*, não avaliado. Variáveis literais de `let`, `defvar` e `setq` são resolvidas, e as condições de exibição (`(background dark)`, `(class color)`) escolhem a variante certa. Temas montados por macros ou por funções de cor (como os do `doom-themes`) não têm cor literal e são recusados com o motivo. Snippets do yasnippet com expressões Elisp perdem a expressão (ou são ignorados, quando dependem dela).
- **Pulsar/Atom:** CSON e LESS são lidos por analisadores mínimos. Variáveis `@syntax-*` com `hsl()`, `rgb()`, `lighten()` e `darken()` funcionam; mixins e operações do LESS não.
- **Notepad++:** as cores são `RRGGBB`. O Codis usa o léxico `python` do tema (ou `cpp`, `javascript`, `java`) para os papéis de sintaxe, e as linguagens definidas pelo usuário viram palavras-chave com os comentários da própria definição.
- **Geany:** nomes de estilo apontam para outros estilos (`comment_line=comment`) e para cores nomeadas; ambos são resolvidos.
- **Kate e GtkSourceView:** as sintaxes só entram como listas de palavras e comentários, não como máquinas de estado. O Kate declara entidades simples no `DOCTYPE`; o Codis as expande ele mesmo, com limite, e recusa entidades que referenciam outras.
- **Brackets:** `LanguageManager.defineLanguage` é extraído como texto; o JavaScript da extensão nunca roda.
- **Thonny:** o tema é lido da árvore sintática do plugin (`ast`), sem importar o arquivo.

## O que o Codis faz com cada coisa

- **Temas:** as cores de interface e de sintaxe são mapeadas para o `Theme` do Codis. Escopos TextMate mais específicos vencem (`keyword.control` sobre `keyword`). Cores com transparência são misturadas sobre o fundo, porque o Tk não tem alfa. Slots que o tema de origem não define são derivados do fundo e do texto, para não herdar cores de outro tema.
- **Snippets:** entram no mesmo motor dos snippets do Codis, para a linguagem declarada. Um `prefix` em lista vira um snippet por prefixo.
- **Linguagens:** só são registradas as que **não existem** no Codis; o realce nativo de Python, JavaScript e das demais é mantido. Extensões de arquivo já mapeadas não são redirecionadas.
- **Gramáticas:** a gramática TextMate vira uma lista de padrões de realce. Regras `match` viram tokens; regras `begin`/`end` viram um token que cobre do início ao fim (com tamanho máximo). A conversão é de melhor esforço e o resultado é mais simples que no VS Code, que mantém estado entre linhas.

## Limites

- Sem execução de código: extensões que só têm código são recusadas na instalação, com o motivo.
- Formatos novos entram registrando um leitor em `src/extcompat/formats/`; o instalador, o diálogo e a busca não precisam mudar.
- Realce simplificado: gramáticas que dependem de `end` com referência ao `begin`, de recursos de regex que o Python não tem, ou de padrões com risco de backtracking explosivo, têm essas regras descartadas.
- Temas de ícones, language servers embutidos, atalhos, menus e configurações do VS Code são ignorados e listados.
- Esquemas Neovim em Lua só são lidos quando as cores estão escritas por extenso (`nvim_set_hl(0, "Normal", { fg = "#..." })`); paletas montadas por variáveis não são avaliadas.
- Gramáticas Tree-sitter do Zed (WASM) não são usadas; o Codis aproveita só as palavras literais de `highlights.scm`.
- Linguagens por nome de arquivo sem extensão (por exemplo `Dockerfile`) não são associadas.

## Segurança

A importação só **lê dados**. Ainda assim, uma extensão vem de terceiros: o Codis lê pacotes com proteção contra caminhos que escapam da pasta, links simbólicos e arquivos descompactados grandes demais, e recusa padrões de realce com risco de travar a interface. Veja [SECURITY.md](../SECURITY.md#modelo-de-segurança-das-extensões-de-outros-editores). XML com declaração de entidades é recusado, `.tar` aceita só arquivos e pastas comuns (links e dispositivos são descartados), e `.jar` é lido como zip, sem carregar nenhuma classe.

## Catálogos online

A busca consulta, em paralelo e só quando você pede, os catálogos marcados na janela. Cada um falha sozinho: o resultado mostra quantos itens vieram de cada fonte ou o motivo do erro, e nada fica preso em "Buscando" (há prazo total para cada busca e para cada download).

| Catálogo | O que traz |
|----------|------------|
| **Open VSX** | extensões do VS Code |
| **JetBrains Marketplace** | plugins e temas do IntelliJ IDEA, PyCharm e demais |
| **Pulsar Package Registry** | pacotes do Pulsar e do Atom |
| **MELPA** | pacotes do Emacs (temas, modos) |
| **GitHub** | qualquer repositório: busque por texto ou cole `dono/repositorio` ou a URL do repositório; serve a Sublime, Zed, Vim, Geany, Notepad++, Kate e o resto |

O Marketplace da Microsoft (VS Code) não está na lista de propósito: os termos de uso dele não permitem acesso por outros produtos, e o Open VSX é o catálogo aberto equivalente.

Como o Codis fala com a rede: só HTTPS (ou `127.0.0.1` em testes), só os hosts de cada catálogo (também nos redirecionamentos), limite de tamanho, prazo total, e tentativa de IPv4 antes de IPv6, para que uma rota IPv6 quebrada não trave a busca. Se o Python não consegue verificar o certificado do servidor (comum no Windows com certificados raiz desatualizados, em antivírus que inspecionam HTTPS ou atrás de proxy corporativo), o Codis tenta o pacote `certifi` (se instalado) e depois o `curl` do sistema, que usa o repositório de certificados do próprio sistema. A verificação **nunca** é desativada; se nada funcionar, a mensagem explica as causas prováveis.

> Os catálogos JetBrains, Pulsar e MELPA foram escritos a partir da documentação pública das APIs e testados contra um servidor simulado, não contra os servidores reais. Se algum deles mudar o formato de resposta, o erro aparece na janela de busca, indicando o catálogo.

## Executar o código de extensões (opcional)

Desligado por padrão. O Codis não embute interpretador nenhum: ele **delega a execução a um runtime externo** (o `node` ou o `python` do seu computador) e fala com ele por JSON em linhas. Assim dá para rodar extensões leves e simples, com limites claros. Muitas extensões não vão funcionar.

**Se o código não inicia:** o diálogo mostra o motivo real (a saída do `node` ou do `python`). Antes da primeira confirmação, o Codis testa o runtime com uma extensão vazia; se o Node falhar só com o modelo de permissões ligado (acontece em algumas versões e sistemas), o teste é refeito sem ele e a confirmação mostra, em destaque, que aquela execução será **sem isolamento de arquivos**.

**Risco.** Uma extensão é um programa de terceiros. Os limites abaixo reduzem acidentes, mas não são uma barreira segura contra código malicioso. Audite o código **antes de baixar**.

### Como liberar

1. No diálogo de extensões, **Execução de código...** abre o aviso geral. Para liberar é preciso marcar as três caixas (risco imenso, auditoria prévia, assunção dos riscos) e digitar `ASSUMO O RISCO`.
2. Selecione a extensão e use **Executar código...**. O diálogo mostra autor, versão, runtime, arquivo de entrada, número de arquivos, o **SHA-256** do conteúdo e os comandos que irão para a paleta; há um botão para abrir a pasta e auditar. Marque as caixas e digite a frase pedida (`EXECUTAR` no isolamento básico; veja *Permissões por extensão*).
3. Os comandos aparecem na paleta (`Ctrl+Shift+P`). O processo só é iniciado quando você usa um deles, e o Codis confere o SHA-256 outra vez nesse momento. Se qualquer arquivo mudou, a confirmação deixa de valer e é preciso confirmar de novo.
4. **Parar código** encerra o processo e tira os comandos da paleta. **Ver saída** mostra o que a extensão escreveu. **Escolher executável...** define qual `node` ou `python` usar. **Permissões...** reabre a confirmação para mudar o que a extensão pode fazer; mudar as permissões reinicia o processo.

No Open VSX, com a execução ligada, o Codis lembra de auditar a extensão antes de baixá-la e mostra o link da página dela.

### O que roda

| Origem | Runtime | O que a extensão consegue fazer |
|--------|---------|---------------------------------|
| VS Code | Node.js 18+ (20+ recomendado) | `commands.registerCommand`, `window.activeTextEditor` com `document` e `edit()`, `showInformationMessage`/`showInputBox`/`showQuickPick`, canais de saída, barra de status, `workspace.getConfiguration` (valores padrão do `package.json`), `Uri`, `Range`, `Position`, `Selection`, `EventEmitter`, `ExtensionContext` com `globalState` |
| Sublime Text | Python 3.8+ | `TextCommand`, `WindowCommand` e `ApplicationCommand`, `view.sel()`, `substr`, `replace`, `insert`, `erase`, `show_input_panel`, `show_quick_panel`, `status_message`, diálogos, `load_settings` |

Chamadas a APIs que o Codis não reproduz (`languages.*`, `debug.*`, webviews, terminais, `EventListener` do Sublime, e assim por diante) não derrubam a extensão: o Codis registra o aviso e a chamada vira um *no-op*. Extensões que dependem delas (servidores de linguagem, depuradores, painéis) não funcionam. Zed (WASM com a API do Zed), JetBrains (JVM), Eclipse (OSGi), Emacs (Elisp), Pulsar/Atom e Brackets (APIs próprias) não têm como rodar aqui.

### Permissões por extensão

Por padrão a extensão roda no isolamento básico (limites abaixo). Quem quiser rodar uma extensão que precisa de mais, por exemplo uma que chama `git` ou um formatador instalado, concede as permissões só a ela, na confirmação:

| Permissão | O que libera | Risco |
|-----------|--------------|-------|
| **Processos** | Abrir outros programas e threads (`child_process`, `worker_threads` e `cluster` no Node; `subprocess`, `os.system` e `multiprocessing` no Python) | alto |
| **Arquivos** | Ler e gravar em qualquer pasta que o seu usuário alcança | alto |
| **Módulos nativos** | Carregar `.node`, DLL e `.so`; `ctypes` e registro do Windows no Python | alto |
| **Variáveis de ambiente** | Receber todas as variáveis do Codis, tokens inclusos (o padrão é um conjunto mínimo) | médio |
| **Sem isolamento** | Tudo acima, sem o modelo de permissões do Node nem o gancho do Python | crítico |

O diálogo explica cada uma, indica os arquivos em que o código parece usar a API correspondente (uma busca textual, que é só uma pista) e exige uma frase proporcional ao risco: `EXECUTAR` (nenhuma ou só ambiente), `ASSUMO O RISCO` (processos, arquivos ou módulos nativos) ou `SEM ISOLAMENTO`. As permissões valem para aquele conteúdo exato da extensão, como a própria confirmação. Quando uma operação é recusada, a mensagem de erro diz qual permissão a liberaria.

No Node, as permissões viram flags do modelo de permissões (`--allow-child-process`, `--allow-worker`, `--allow-addons`, `--allow-fs-read=*` e `--allow-fs-write=*`). Se a versão instalada não aceita a flag, o diálogo avisa que a permissão fará o Node rodar sem esse modelo.

### Limites aplicados ao processo

Valem no isolamento básico; cada permissão acima remove o limite correspondente.

- **Ambiente reduzido:** sem variáveis de credencial (`*TOKEN*`, `*KEY*`, `*SECRET*`...), `HOME` apontando para a pasta de dados da extensão.
- **Node:** quando o Node tem o modelo de permissões (20+), leitura só na pasta da extensão e gravação só na pasta de dados; `child_process` e `worker_threads` ficam bloqueados. Sem ele, o diálogo avisa que não há isolamento de arquivos.
- **Python:** modo isolado (`-I`), com um gancho de auditoria que bloqueia criação de processos, `ctypes` e leitura ou gravação fora das pastas permitidas.
- **Rede não é restringida** em nenhum dos dois.
- **Tempo e volume:** um comando sem sinal do processo por 120 s é encerrado (esperar uma resposta sua não conta), mensagens grandes demais ou em enxurrada derrubam o processo, e o Node roda com heap limitado.
- **Pelo Codis:** só o editor ativo é visto e editado, uma edição por vez, e a extensão não toca nos outros arquivos do projeto.

O estado (liga geral, confirmações e permissões por extensão) fica em `extension_code.json`, ao lado da pasta das extensões. Confirmações antigas, sem permissões, continuam valendo como isolamento básico.
