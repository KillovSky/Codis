# Atalhos de Teclado

Referência completa dos atalhos padrão do Codis. Todos operam sobre a janela principal e podem ser redefinidos em **Configurações → Atalhos de Teclado…** (Key Remapper).

O esquema segue três famílias, para que a combinação seja previsível:

| Família | Uso | Exemplo |
|---------|-----|---------|
| `Ctrl+letra` | Edição e arquivo (convenções universais) | `Ctrl+S`, `Ctrl+F` |
| `Ctrl+Shift+letra` | Painéis da barra lateral e do rodapé | `Ctrl+Shift+E` (Explorer) |
| `Ctrl+Alt+letra` | Ferramentas, modos e janelas auxiliares | `Ctrl+Alt+C` (Calculadora) |

Cada combinação executa uma única ação, e os mesmos atalhos aparecem nos menus, nos tooltips da Activity Bar e na janela **Ajuda → Referência de Atalhos**.

---

## Geral

| Atalho | Ação |
|--------|------|
| `Ctrl+Shift+P` | Abrir Paleta de Comandos |
| `Ctrl+P` | Abertura Rápida de Arquivos |
| `Ctrl+,` | Configurações |
| `F11` | Tela cheia |
| `Ctrl+Alt+Z` | Modo Zen (sem distrações) |

---

## Arquivo

| Atalho | Ação |
|--------|------|
| `Ctrl+N` | Novo arquivo |
| `Ctrl+O` | Abrir arquivo |
| `Ctrl+S` | Salvar |
| `Ctrl+Shift+S` | Salvar como |
| `Ctrl+W` | Fechar aba ativa |
| `Alt+F4` | Sair |

---

## Edição

| Atalho | Ação |
|--------|------|
| `Ctrl+Z` | Desfazer |
| `Ctrl+Y` | Refazer |
| `Ctrl+Shift+Z` | Refazer (alternativo) |
| `Ctrl+X` | Recortar |
| `Ctrl+C` | Copiar |
| `Ctrl+V` | Colar |
| `Ctrl+A` | Selecionar tudo |
| `Ctrl+L` | Selecionar linha atual |
| `Ctrl+D` | Duplicar linha (com Multi-Cursor ativo, seleciona a próxima ocorrência) |
| `Ctrl+Shift+K` | Apagar linha |
| `Alt+↑` / `Alt+↓` | Mover linha para cima / para baixo |
| `Alt+Shift+→` / `Alt+Shift+←` | Expandir / contrair a seleção |
| `Ctrl+/` | Alternar comentário |
| `Shift+Alt+F` | Formatar documento |
| `Ctrl+Shift+V` | Histórico de colagem |
| `Insert` | Alternar modo sobrescrita |

---

## Busca e Navegação

| Atalho | Ação |
|--------|------|
| `Ctrl+F` | Buscar no arquivo |
| `Ctrl+H` | Buscar e substituir |
| `Ctrl+Shift+F` | Buscar em todos os arquivos |
| `F3` / `Shift+F3` | Próxima / anterior ocorrência |
| `Esc` | Fechar barra de busca |
| `Ctrl+G` | Ir para linha |
| `Ctrl+Shift+O` | Ir para símbolo |
| `F8` / `Shift+F8` | Próximo / anterior problema (lint) |
| `F7` / `Shift+F7` | Próximo / anterior hunk de diff |

---

## Abas

| Atalho | Ação |
|--------|------|
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Próxima / aba anterior |
| `Ctrl+PageDown` / `Ctrl+PageUp` | Próxima / aba anterior |
| `Ctrl+1` … `Ctrl+8` | Ir direto para a aba N |
| `Ctrl+9` | Ir para a última aba |
| `Ctrl+Shift+T` | Reabrir a última aba fechada |
| `Ctrl+\` | Alternar foco entre os dois painéis do editor dividido |

---

## Painéis

| Atalho | Painel |
|--------|--------|
| `Ctrl+Shift+E` | Explorer |
| `Ctrl+Shift+F` | Pesquisa em arquivos |
| `Ctrl+Shift+G` | [Git](git.md) |
| `Ctrl+Shift+D` | Executar e depurar |
| `Ctrl+Shift+X` | Extensões |
| `Ctrl+Shift+A` | Assistente de IA |
| `Ctrl+Shift+B` | Bookmarks |
| `Ctrl+Shift+N` | Scratchpad |
| `Ctrl+Shift+M` | Problemas |
| `Ctrl+Shift+J` | Snippets |
| `Ctrl+Shift+R` | Regex Playground |
| `Ctrl+Shift+C` | Color Picker |
| `Ctrl+Shift+Q` | SQL Studio (painel inferior) |
| `Ctrl+Shift+H` | [SSH Remoto](remote-ssh.md) |
| `Ctrl+Shift+U` | [Acessibilidade](acessibilidade.md) |
| `Ctrl+Shift+W` | Workspace Switcher ([Workspace](workspace-projeto.md)) |
| `` Ctrl+` `` | Abrir/focar Terminal |

Pressionar o atalho de um painel já aberto recolhe a barra lateral.

---

## Ferramentas e Janelas

| Atalho | Ação |
|--------|------|
| `Ctrl+Alt+L` | [Chat ao Vivo](chat.md) |
| `Ctrl+Alt+T` | Gerenciador de Tarefas |
| `Ctrl+Alt+W` | Time Tracker |
| `Ctrl+Alt+D` | Diff de textos |
| `Ctrl+Alt+F` | Formatador de código |
| `Ctrl+Alt+B` | Paint |
| `Ctrl+Alt+C` | Calculadora |
| `Ctrl+Alt+K` | Relógio |
| `Ctrl+Alt+R` | Macro Toolbar |
| `Ctrl+Alt+X` | Gerenciador de Processos |
| `Ctrl+Alt+Y` | [Preview Web](embed-e-preview.md#2-preview-web-navegador-real-embutido) |
| `Ctrl+Alt+P` | Painel Pomodoro |
| `Ctrl+Alt+V` | Modo Vim |
| `Ctrl+Alt+N` | K-UI |

O painel de [Colaboração](colaboracao.md) e o Zen Player são abertos pelo menu **Ferramentas**.

---

## Multi-Cursor

| Atalho | Ação |
|--------|------|
| `Ctrl+Alt+M` | Ativar/desativar Multi-Cursor |
| `Ctrl+Alt+↑` / `Ctrl+Alt+↓` | Adicionar cursor acima/abaixo |
| `Ctrl+D` | Selecionar a próxima ocorrência |
| `Ctrl+Shift+L` | Selecionar todas as ocorrências |
| `Alt+Clique` | Adicionar cursor no ponto clicado |

Os atalhos de seleção só atuam com o Multi-Cursor ativo; detalhes em [Inteligência do Editor](inteligencia-editor.md#multi-cursor).

---

## Notas de linha

| Atalho | Ação |
|--------|------|
| `Ctrl+Alt+S` | Adicionar/editar nota na linha do cursor ([Sticky Note Gutter](inteligencia-editor.md#sticky-note-gutter)) |

---

## Zoom

| Atalho | Ação |
|--------|------|
| `Ctrl+=` | Aumentar zoom |
| `Ctrl+-` | Diminuir zoom |
| `Ctrl+0` | Resetar zoom (100%) |
| `Ctrl+Alt+=` | Aumentar a interface (+10%) |
| `Ctrl+Alt+-` | Diminuir a interface (-10%) |
| `Ctrl+Alt+0` | Interface em tamanho automático |

O zoom `Ctrl` afeta só o texto do editor; os atalhos `Ctrl+Alt` ajustam a **escala da interface** inteira (a mesma opção `ui_scale` das Configurações).

---

## Execução

| Atalho | Ação |
|--------|------|
| `F5` | Executar arquivo atual |
| `Shift+Alt+F` | Formatar documento |

---

## LSP

| Atalho | Ação |
|--------|------|
| `F12` | Ir para definição |
| `Ctrl+F12` | Ir para implementação |
| `Shift+F12` | Encontrar referências |
| `F6` | Renomear símbolo |
| `Ctrl+.` | Ações de código (quick fixes) |

---

## Bookmarks

| Atalho | Ação |
|--------|------|
| `Ctrl+F2` | Adicionar bookmark |
| `F2` / `Shift+F2` | Próximo / anterior bookmark |
| `Ctrl+Shift+B` | Abrir o painel de Bookmarks |

---

## Atalhos Específicos do Vim Mode

Ao entrar no Vim Mode (`Ctrl+Alt+V`), uma janela CLI separada é aberta. Os seguintes comandos Vim estão disponíveis nela:

### Modo NORMAL

| Tecla | Ação |
|-------|------|
| `h` `j` `k` `l` | Mover cursor (esq, baixo, cima, dir) |
| `w` `b` `e` | Mover por palavra (frente, trás, fim) |
| `gg` | Início do arquivo |
| `G` | Fim do arquivo |
| `dd` | Apagar linha |
| `yy` | Copiar linha (yank) |
| `p` `P` | Colar depois / antes |
| `u` | Desfazer |
| `Ctrl+R` | Refazer |
| `i` `I` | Entrar em INSERT (cursor / início da linha) |
| `a` `A` | Entrar em INSERT (após cursor / fim da linha) |
| `o` `O` | Nova linha abaixo / acima e INSERT |
| `v` | Entrar em VISUAL |
| `V` | Entrar em V-LINE |
| `r` | Entrar em REPLACE (um char) |
| `:` | Entrar em COMMAND |
| `Esc` | Voltar a NORMAL |

### Modo COMMAND

| Comando | Ação |
|---------|------|
| `:w` | Salvar arquivo |
| `:q` | Sair do Vim Mode |
| `:q!` | Sair sem salvar |
| `:wq` | Salvar e sair |

---

## K-UI Spotlight (K-UI)

Quando o K-UI está ativo, `Ctrl+Space` abre o **Spotlight** - uma paleta de comandos holográfica que lista todos os comandos disponíveis com busca fuzzy instantânea.

`Ctrl+E` alterna o explorador de arquivos holográfico.

---

## Observação sobre Atalhos de Clipboard

Os atalhos `Ctrl+C`, `Ctrl+X` e `Ctrl+V` funcionam de forma inteligente:

- Se o foco estiver em um campo de texto (`Entry`): operam sobre esse campo.
- Se o foco estiver no editor (`Text`): delegam ao handler interno do editor (que também registra o histórico de colagem).
- Em qualquer outro caso: operam sobre o editor ativo.
