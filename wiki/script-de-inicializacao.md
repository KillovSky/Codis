# Script de inicialização (`startup.py`)

O `~/.codis/startup.py` é um script pessoal que o Codis executa a cada abertura, depois que os plugins carregam. Serve para ajustes pequenos demais para virar um plugin: um atalho, um comando, uma reação a um evento, uma configuração.

Dentro dele existe um objeto `api`, o mesmo [`PluginAPI`](plugins.md) que os plugins recebem. Tudo o que um plugin consegue registrar, o script também consegue, e é desfeito sozinho quando o script é recarregado.

## Como abrir e editar

1. Abra a paleta de comandos e rode **Plugins: Abrir script de inicialização**. Se o arquivo não existir, ele é criado com um modelo e aberto no editor.
2. Escreva o código usando `api`.
3. Salve. O script é recarregado na hora, sem reiniciar o Codis.

O mesmo vale para o botão correspondente da tela inicial do Codis (launcher).

## Quando ele roda

- **Na abertura**, depois do carregamento dos plugins e antes do evento `app_ready`. Ele roda na thread da interface, então um script lento atrasa a abertura. Acima de 250 ms o Codis registra um aviso no log.
- **Ao salvar** o próprio `startup.py` no Codis (desligável, veja abaixo).
- **Pelo comando** *Plugins: Recarregar script de inicialização*.

A cada recarga, tudo o que a execução anterior registrou (comandos, atalhos, menus, eventos, timers, painéis) é desfeito antes de o código rodar de novo. Não é preciso escrever limpeza.

Um arquivo que só tem comentários e a docstring inicial, como o modelo recém-criado, é ignorado: nenhuma `PluginAPI` é criada.

## Erros

| Situação | O que acontece |
|----------|----------------|
| Erro de sintaxe | O script não roda. Na abertura o erro (com a linha) vai para o log; num recarregamento manual ou ao salvar aparece uma janela. |
| Exceção durante a execução | O que o script já tinha registrado é desfeito e o erro é tratado como acima. O log guarda o traceback completo. |
| Script lento (mais de 250 ms) | Roda normalmente; o log avisa que a abertura foi atrasada. |

## Opções que podem ser alteradas

Todas são chamadas em `api`. As assinaturas completas estão em `src/plugins/api.py` e os exemplos de cada grupo na página de [Plugins](plugins.md).

### Comandos e atalhos

```python
api.register_command("meu.ola", "Dizer olá", lambda: api.show_message("Olá!"),
                     category="Pessoal", doc="Mostra uma saudação.")
api.add_keybinding("<Control-Alt-o>", "meu.ola")
api.run_command("meu.ola")
api.wrap_command("meu.ola", before=lambda: True, after=lambda resultado: None)
```

`register_command` cria o item da paleta; `add_keybinding` liga uma tecla ao comando (o formato é o do Tk, como `<Control-Alt-o>`); `wrap_command` executa algo antes ou depois de um comando já registrado, e `before` devolvendo `False` cancela a execução. O argumento `when=` esconde o comando enquanto a condição for falsa.

### Eventos

```python
api.on("file_save", lambda path: api.show_message(f"Salvo: {path.name}"))
api.on("before_save", lambda path: path.suffix != ".bak")   # False cancela
api.on_lang("python", lambda path: api.show_message("Python aberto"))
api.once("app_ready", lambda: api.show_message("Pronto"))
```

Eventos disponíveis: `app_ready`, `app_exit`, `file_open`, `file_close`, `file_save`, `after_save`, `before_save`, `before_format`, `after_format`, `text_change`, `tab_change`, `cursor_move`, `lint_complete`, `theme_change`, `lang_change`, `workspace_set`, `workspace_close`, `git_commit`. O argumento de cada um está na tabela de eventos de [Plugins](plugins.md). O handler declara só os argumentos que quer receber.

### Interface

```python
api.add_menu_item("Plugins", "Meu comando", lambda: api.run_command("meu.ola"))
api.add_context_menu_item("editor", "Minha ação", lambda: None)
api.add_status_item("hora", lambda: time.strftime("%H:%M"), side="right")
api.add_sidebar_panel("meu_painel", "🔧", lambda parent: MeuWidget(parent), "Meu painel")
api.add_settings_section("Pessoal", [...])
```

### Editor e arquivos

```python
api.get_text(); api.set_text("..."); api.get_selection(); api.replace_selection("...")
api.insert_at_cursor("texto"); api.get_cursor_position(); api.set_cursor_position(10, 0)
api.get_active_file(); api.get_active_lang(); api.open_file("caminho"); api.save_file()
api.get_workspace_folder(); api.get_workspace_files("**/*.py")
```

### Aparência, linguagens e formatação

```python
api.register_theme("meu_tema", Theme(...))
api.register_language("minha", patterns=[...], keywords=[...], extensions=[".mn"], comment="#")
api.register_formatter("minha", lambda texto: texto.strip() + "\n")
api.add_highlight(10, 0, 10, 20, bg="#ffee99")
```

### Configuração e armazenamento

```python
api.get_config("tab_size", 4)
api.set_config("tab_size", 2)
api.watch_config("theme", lambda novo: None)
api.get_storage().set("contador", 1)       # ~/.codis/plugin_data/startup.json
```

Chaves que guardam credenciais (`*token*`, `*api_key*`...) e as que controlam a segurança de plugins (`plugin_*`, `updater_url`) não podem ser lidas nem alteradas pelo script.

### Diálogos, tempo e área de transferência

```python
api.show_info("Título", "Texto"); api.ask_input("Título", "Pergunta:")
api.set_timeout(500, funcao); api.set_interval(1000, funcao); api.debounce(300, funcao)
api.read_clipboard(); api.write_clipboard("texto")
```

Para adiar trabalho pesado sem atrasar a abertura, use `api.set_timeout(0, funcao)`: ela roda logo depois que a interface terminar de carregar.

## Comandos de apoio

| Comando | Para que serve |
|---------|----------------|
| *Plugins: Abrir script de inicialização* | Cria (a partir do modelo) e abre o `startup.py` |
| *Plugins: Recarregar script de inicialização* | Executa o script de novo e mostra erros numa janela |
| *Plugins: Descrever comando…* | Mostra origem, atalhos e documentação de um comando |
| *Plugins: Avaliar expressão…* | Avalia uma expressão Python com `api` no escopo (indisponível em workspace restrito) |

## Configuração

| Chave | Padrão | Efeito |
|-------|--------|--------|
| `plugin_reload_on_save` | `true` | Recarrega o `startup.py` (ou o plugin) ao salvá-lo no Codis. Com `false`, só o comando de recarga atualiza |

## Cuidados

- O script roda dentro do processo do Codis, com as permissões dele e sem a verificação de segurança aplicada a plugins. Escreva ali apenas o que você entende.
- Mantenha-o curto e rápido. Trabalho demorado vai para um [plugin](plugins.md) ou para uma thread própria.
- Se o script quebrar a abertura, renomeie ou apague `~/.codis/startup.py`: o Codis volta a abrir normalmente.
