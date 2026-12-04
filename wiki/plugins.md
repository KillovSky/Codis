# Plugins

Plugins estendem o Codis sem alterar o código dele: comandos, atalhos, menus, painéis, temas, linguagens, formatadores e reação a eventos. Um plugin é um arquivo `.py`, uma pasta com `plugin.py` ou um `.zip`.

## Estrutura de um plugin

```python
# meu_plugin.py
from src.plugins.api import PluginAPI, PluginManifest

MANIFEST = PluginManifest(
    name="meu_plugin",
    version="1.0.0",
    author="Você",
    description="Faz algo útil.",
)


def activate(api: PluginAPI) -> None:
    api.register_command("meu_plugin.ola", "Dizer olá", lambda: api.show_message("Olá!"))
    api.add_keybinding("<Control-Alt-o>", "meu_plugin.ola")


def deactivate() -> None:
    pass  # opcional; o que foi registrado pela api é desfeito sozinho
```

`MANIFEST` deve usar valores literais: o Codis o lê sem executar o plugin, para conferir versão e dependências antes de rodar qualquer código.

## Instalação

- **Copiando** o arquivo ou a pasta para `~/.codis/plugins/` e reiniciando (ou usando *Recarregar*).
- **Pela interface**: menu Plugins, *Instalar de arquivo*, ou o painel de Plugins (loja).

Plugins em pasta podem ter vários arquivos e usar imports relativos (`from .util import x`).

## Verificação de segurança

Um plugin roda dentro do processo do Codis, com as mesmas permissões dele. Por isso a verificação feita antes de carregar é um aviso ao usuário, não uma barreira: ela ajuda a perceber o que merece atenção, e não impede um plugin malicioso e determinado.

- **Bloqueados** (pedem confirmação explícita na instalação; no carregamento automático são recusados): imports de `os`, `subprocess`, `socket`, `ctypes`, `importlib`, entre outros, e chamadas a `eval`, `exec`, `compile`, `__import__`, além de acesso a atributos internos (`__subclasses__`, `__globals__`...).
- **Com aviso** (mostrados ao instalar): `pathlib`, `shutil`, `requests`, `urllib`, `threading`, `sqlite3`, `sys`, entre outros.

A análise cobre todos os arquivos `.py` do plugin e usa a AST; imports citados em comentários ou textos não contam. A confiança dada a um plugin vale para o conteúdo inteiro dele: se qualquer arquivo mudar, a análise é refeita.

Plugins não leem nem alteram configurações que guardam credenciais (`*token*`, `*api_key*`...) nem as que controlam a segurança de plugins (`plugin_*`, `updater_url`). Instale apenas plugins de fontes em que você confia.

## Dependências e compatibilidade

- `dependencies=["outro_plugin"]` faz o `outro_plugin` carregar primeiro; se ele não existir ou falhar, o plugin não carrega, e dependência circular é recusada.
- `min_codis` e `api_version` são conferidos: um plugin que exige um Codis mais novo, ou uma API de versão maior que a atual (`4.x`), não é executado.
- `api.require("outro_plugin")` devolve o módulo de outro plugin ativo ou levanta `LookupError`.

## API do plugin

O objeto `PluginAPI` chega em `activate(api)`. Tudo o que o plugin registra por ele (comandos, atalhos, menus, painéis, eventos, temas, linguagens, timers...) é desfeito quando o plugin é desativado, recarregado ou desinstalado.

### Informações e Notificações

```python
api.show_message("Mensagem")                          # Notificação na status bar (3s)
api.show_message("Mensagem", level="warning")          # Níveis: "info", "warning", "error"
api.show_message("Permanente", duration=0)              # 0 = não desaparece sozinha
api.show_info("Título", "Texto")                        # Diálogo modal informativo
api.show_warning("Título", "Texto")                      # Diálogo modal de aviso
api.show_error("Título", "Texto")                        # Diálogo modal de erro
```

> A versão do Codis está disponível como `APP_VERSION` em `src.constants` (não há um método `api.get_version()`).

### Editor

```python
editor = api.get_active_editor()           # EditorPane ativo (ou None)
content = api.get_text()                   # Texto completo do editor ativo
selection = api.get_selection()            # Texto selecionado
api.insert_at_cursor("texto")              # Insere no cursor
api.replace_selection("novo")              # Substitui a seleção
api.set_text("novo conteúdo")              # Substitui todo o conteúdo
api.get_cursor_position()                  # (linha, coluna)
api.set_cursor_position(42, 0)             # Move o cursor para linha 42, coluna 0
api.scroll_to_line(42)                     # Rola a view até a linha 42
api.get_active_file()                      # Path do arquivo ativo (ou None)
api.get_active_lang()                      # Linguagem do arquivo (ex: "python")
```

### Comandos

```python
api.register_command("meu.ordenar", "Ordenar linhas", ordenar, category="Texto",
                     doc="Ordena as linhas selecionadas.", when=lambda: api.get_active_editor())
api.run_command("meu.ordenar")            # executa pelo id
api.add_keybinding("<Control-Alt-o>", "meu.ordenar", when=lambda: api.get_selection())
api.add_menu_item("Plugins", "Ordenar linhas", ordenar, accelerator="Ctrl+Alt+O")
```

`when` esconde o comando da paleta e impede a execução enquanto for falso. Atalhos de plugin não substituem os do Codis: se o `when` do atalho for falso, a tecla segue para os outros vínculos.

Para consultar: `api.list_commands()` e `api.describe_command(id)` devolvem rótulo, origem, atalhos e documentação. A paleta tem *Plugins: Descrever comando…*.

#### Acoplando comportamento a um comando

```python
api.wrap_command("meu.ordenar",
    before=lambda: api.get_selection() != "",                 # False cancela
    around=lambda proximo: (api.show_message("..."), proximo())[1],
    after=lambda resultado: api.show_message("Pronto"),
)
```

Vale para comandos executados por `run_command`, pela paleta e por atalhos de plugin. Atalhos diretos dos comandos internos do Codis não passam por aqui; para eles use os eventos canceláveis (`before_save`, `before_format`).

### Recursos que se ligam e desligam

```python
api.register_toggle("avisos", "Avisos ao salvar", on_enable=ligar, on_disable=desligar)
api.is_toggle_on("avisos")
```

Cria o comando `meu_plugin.avisos.toggle` na paleta e guarda o estado entre sessões.

### Eventos

```python
api.on("file_save", lambda path: api.show_message(f"Salvo: {path.name}"))
api.on("before_save", lambda path: path.suffix != ".bak")     # False cancela o salvamento
api.on("file_open", formatar_ao_abrir, lang="python")          # só para essa linguagem
api.on_lang("python", ao_abrir_python)
api.on("app_ready", iniciar, priority=10)                      # maior prioridade roda primeiro
api.once("app_ready", uma_vez)
api.emit("meu_plugin.pronto", dados)                           # eventos próprios, com namespace
```

O handler declara só os argumentos que quer receber (`lambda: ...` ou `lambda path: ...`). A exceção de um handler é registrada no Output e não impede os outros.

| Evento | Argumento |
|--------|-----------|
| `app_ready`, `app_exit` | nenhum |
| `file_open`, `file_close`, `file_save`, `after_save` | `Path` do arquivo |
| `before_save` | `Path`; devolver `False` cancela (vale para o comando Salvar) |
| `before_format` | editor; devolver `False` cancela |
| `after_format`, `text_change` | editor |
| `tab_change` | índice da aba |
| `cursor_move` | `(linha, coluna)` |
| `lint_complete` | lista de diagnósticos |
| `theme_change` | tema |
| `lang_change` | id da linguagem |
| `workspace_set`, `workspace_close` | `Path` da pasta |
| `git_commit` | mensagem do commit |
| `plugin_loaded`, `plugin_unloaded` | id do plugin |

### Sintaxe, temas e editor

```python
api.register_theme("meu_tema", Theme(...))            # ou api.register_theme(Theme(...))
api.register_language("minha", patterns=[...], keywords=[...], label="Minha", extensions=[".mn"], comment="#")
api.get_language_meta("minha")                         # comment_block, bracket_pairs, indent_rules, lsp_command
api.register_formatter("minha", lambda texto: texto.strip() + "\n", priority=5)
api.add_highlight(10, 0, 10, 20, bg="#ffee99")
```

`register_symbol_provider` e `register_code_action_provider` registram provedores, mas o esboço e o LSP ainda não os consultam.

Formatadores de plugin são usados por *Formatar documento*; havendo vários, vale o de maior `priority`, e se ele falhar o próximo é tentado.

### Interface

```python
api.add_sidebar_panel("meu_painel", "🔧", lambda parent: MeuWidget(parent), "Meu painel")
api.add_status_item("meu_item", lambda: "42", click_fn=abrir, side="right", tooltip="Contagem")
api.update_status_item("meu_item")
api.add_context_menu_item("editor", "Minha ação", acao)                    # "editor"
api.add_context_menu_item("file_tree", "Minha ação", lambda caminho: ...)  # recebe o alvo
```

O texto de `add_status_item` é reavaliado a cada 1,5 s e em `update_status_item`.

### Canal de saída, armazenamento e configuração

```python
canal = api.create_output_channel("Meu plugin")
canal.append("linha")
canal.show()

dados = api.get_storage()        # guardado em ~/.codis/plugin_data/<id>.json
dados.set("contador", 1)
dados.get("contador", 0)

api.get_config("tab_size", 4)
api.watch_config("theme", lambda novo: ...)
```

`set_config` grava e persiste; credenciais e chaves de segurança de plugins são protegidas (veja acima).

### Workspace e arquivos

```python
api.get_workspace_folder()
api.get_workspace_files("**/*.py", exclude=["**/dist/**"])
```

Pastas como `.git`, `node_modules` e `.venv` são sempre puladas, e o padrão não pode sair da pasta de busca.

### Temporizadores

```python
api.set_timeout(500, funcao)
api.set_interval(1000, funcao)
api.debounce(300, funcao)
api.throttle(300, funcao)
api.clear_timer(handle)
```

As funções rodam na thread da interface, então podem mexer em widgets com segurança.

### Referência rápida

Outros métodos públicos de `PluginAPI` (assinaturas em `src/plugins/api.py`).

| Método | Descrição |
|--------|-----------|
| `register_language(lang_id, patterns=None, keywords=None, label=None, extensions=None, comment=None, comment_block=None, *, indent_rules=None, bracket_pairs=None, lsp_command=None)` | Registra uma nova linguagem (highlight, extensões, comentários, indentação, LSP) |
| `remove_highlight(tag="plugin_highlight")` | Remove o highlight da tag no editor ativo |
| `add_status_item(item_id, text_fn, click_fn=None, side="right", *, tooltip="", priority=0)` | Adiciona item na barra de status |
| `update_status_item(item_id)` / `remove_status_item(item_id)` | Atualiza / remove um item da barra de status |
| `add_context_menu_item(context, label, handler, *, when=None)` | Adiciona item a um menu de contexto |
| `add_settings_section(category, settings)` | Adiciona uma seção do plugin na janela de Configurações |
| `once(event, handler)` / `off(event, handler)` | Assina um evento uma única vez / remove o handler |
| `emit(event, *args, **kwargs)` | Dispara um evento entre plugins (use nomes com namespace, ex.: `"meu_plugin.dados_prontos"`) |
| `get_all_editors()` | Lista todos os painéis de editor abertos |
| `get_line(line)` / `get_line_count()` / `get_visible_range()` | Texto de uma linha (base 1), total de linhas e faixa de linhas visíveis no editor ativo |
| `save_file()` | Salva o arquivo ativo |
| `find_files(pattern, *, root=None, max_results=1000)` | Busca arquivos por glob sob `root` (padrão: workspace) |
| `ask_input(prompt, title="Input", *, initial="")` | Diálogo de texto; retorna `str` ou `None` |
| `ask_yesno(question, title="Confirmar")` | Diálogo sim/não; retorna `bool` |
| `ask_choice(title, prompt, choices)` | Diálogo de escolha; retorna o item ou `None` |
| `open_file_dialog(**kw)` / `open_files_dialog(**kw)` / `save_file_dialog(**kw)` / `ask_directory(**kw)` | Diálogos de arquivo/pasta; retornam `Path`, lista de `Path` ou `None` |
| `t(key, **kwargs)` | Traduz uma chave no idioma atual |
| `watch_config(key, callback)` / `migrate_config(migrations)` | Observa mudanças de uma chave / renomeia chaves de configuração |
| `read_clipboard()` / `write_clipboard(text)` | Lê / grava a área de transferência |

---

## Script de inicialização do usuário

Para ajustes pessoais pequenos demais para virar um plugin, existe `~/.codis/startup.py`. Ele roda depois que os plugins carregam, com um `api` no escopo (a mesma `PluginAPI`).

- *Plugins: Abrir script de inicialização* cria o arquivo a partir de um modelo e o abre.
- Salvar o arquivo no editor o recarrega; o que a execução anterior registrou é desfeito antes.
- *Plugins: Recarregar script de inicialização* faz o mesmo sem salvar e mostra os erros numa janela.
- Um arquivo só com comentários é ignorado, e um script que passa de 250 ms gera um aviso no log.

Tudo o que o script pode alterar, com exemplos, está em [Script de inicialização](script-de-inicializacao.md).

## Recarregar ao salvar

Ao salvar, no próprio Codis, um arquivo dentro de `~/.codis/plugins/`, o plugin correspondente é recarregado. Para desligar, defina `plugin_reload_on_save` como `false`.

## Avaliar expressão

*Plugins: Avaliar expressão…* executa uma expressão Python com `api` no escopo e mostra o resultado, útil para testar chamadas enquanto se escreve um plugin. Fica indisponível em workspace restrito.

## PluginManifest

```python
@dataclass
class PluginManifest:
    name:           str              # obrigatório; id único
    version:        str = "1.0.0"
    author:         str = ""
    description:    str = ""
    homepage:       str = ""
    repository:     str = ""
    icon:           str = "🔌"
    api_version:    str = "4.0"      # versão maior que a do Codis impede o carregamento
    tags:           list[str] = []
    license:        str = ""
    category:       str = "Geral"
    min_codis:      str = "1.0.0"    # versão mínima do Codis
    readme:         str = ""
    keywords:       list[str] = []
    capabilities:   list[str] = []   # informativo
    dependencies:   list[str] = []   # ids de plugins que precisam carregar antes
    engines:        dict = {}        # informativo
    changelog:      str = ""
    funding:        str = ""
    preview:        bool = False     # marca como experimental
    isolated:       bool = False     # roda em processo separado
```

## Extensões de outros editores

Temas, snippets e linguagens de extensões do VS Code, Sublime, JetBrains, Emacs, Eclipse, Pulsar, Notepad++, Geany, Kate, gedit, Helix e outros podem ser importados sem escrever plugin: veja [Extensões de outros editores](extensoes-compat.md). O código dessas extensões não é executado.

## Plugins em ZIP

O `.zip` deve conter `plugin.py` na raiz (ou dentro de uma única pasta, que é descartada). Entradas que escapariam da pasta de destino fazem a instalação falhar, e o tamanho total é limitado. A instalação prepara os arquivos ao lado e só troca a versão antiga quando tudo está íntegro.

## Gerenciador de plugins

O painel de Plugins lista os instalados, permite ativar, desativar, recarregar e desinstalar, e mostra erros de carregamento. Desinstalar apaga os arquivos, a confiança registrada e o plugin da memória.

## Limpeza automática

Ao desativar um plugin, o Codis chama `deactivate()` (se existir; um erro ali não interrompe a limpeza) e desfaz, na ordem inversa, tudo o que foi registrado pela `api`: assinaturas de eventos, comandos, atalhos, menus, painéis, itens da barra de status, temas, linguagens, formatadores, seções de configuração, observadores, timers e canais. Se `activate()` falhar no meio, o mesmo é feito com o que já tinha sido registrado.

## Plugins em processo isolado

Com `isolated=True`, o plugin roda em um processo separado do Codis e não é executado no processo principal em momento algum, nem para ler o manifesto. Se o processo não puder ser iniciado, o plugin é recusado.

O plugin isolado não recebe a `PluginAPI` completa, e sim uma interface reduzida por mensagens:

```python
def activate(api):
    api.append_output("Meu plugin", "olá")
    api.set_status("pronto")
    api.log_info("iniciado")

def on_file_save(dados):          # eventos chegam como on_<evento>(dados)
    api.append_output("Meu plugin", dados["args"][0])
```

Um processo que fica sem responder por mais de `plugin_heartbeat_s` segundos (padrão 30) é encerrado; o plugin envia sinais de vida sozinho enquanto estiver saudável. Se o Codis fechar, o processo isolado também termina. O isolamento reduz o impacto de travamentos; não é uma barreira de segurança contra código malicioso.
