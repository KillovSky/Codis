# Primeiros Passos

Este guia cobre tudo que você precisa para instalar e rodar o Codis pela primeira vez.

---

## Requisitos

| Componente | Versão mínima | Notas |
|---|---|---|
| Python | 3.12+ | Latest recomendado |
| Tkinter | Incluso no Python | `sudo apt install python3-tk` no Ubuntu/Debian |
| Git | qualquer | Opcional - necessário apenas para o painel Git |
| Node.js | qualquer | Opcional - necessário para linting JS/TS |

> **O Codis não possui dependências Python obrigatórias.** Funciona com a stdlib pura.
> Todos os pacotes em `requirements.txt` são opcionais e ativam funcionalidades extras.

### Dependências opcionais

No Gerenciador de Pacotes (`python run.py --pip`), a aba **Codis Deps** mostra tudo o que o Codis pode usar, agrupado por finalidade: recursos do editor, linguagens e depuração, qualidade de código, bancos de dados, **compilar o Codis** (PyInstaller) e desenvolvimento. Ela:

- verifica **no ambiente em que o pip instala** (o venv escolhido), sem importar os pacotes, então um módulo que depende de uma biblioteca nativa não trava a lista;
- mostra a versão instalada, avisa quando está abaixo do mínimo e oferece **Atualizar**;
- tem conjuntos prontos: **Recursos comuns**, **Essenciais**, **Compilar o Codis** e **Desenvolver no Codis**, sempre pedindo confirmação com a lista exata de pacotes;
- **nunca instala `python-mpv` nem `python-vlc` em lote**. Esses pacotes precisam da libmpv ou do VLC no sistema (o pip não os instala) e, sem eles, o módulo não carrega. A aba procura a biblioteca no disco e, se faltar, mostra como obtê-la em vez de oferecer a instalação;
- **Copiar diagnóstico** gera um texto com Python, sistema, Tcl/Tk, Git e o estado de cada dependência, útil para relatar problemas.

| Ferramenta | Instalação | Funcionalidade |
|---|---|---|
| `send2trash` | `pip install send2trash` | Lixeira nativa do SO (sem ela: lixeira do projeto em `.codis_trash/`) |
| `Pillow` | `pip install Pillow` | Nebulosas/auroras no K-UI (recomendado) |
| `pylsp` | `pip install python-lsp-server` | LSP para Python |
| `pyright` | `npm i -g pyright` | LSP TypeScript/Python (alternativa) |
| `eslint` | `npm i -g eslint` | Linting JavaScript/TypeScript |
| `prettier` | `npm i -g prettier` | Formatação JS/TS/CSS/HTML/JSON |
| `pylint` | `pip install pylint` | Análise aprofundada de Python |
| `mypy` | `pip install mypy` | Checagem de tipos Python |
| `flake8` | `pip install flake8` | Estilo + erros Python |
| `typescript-language-server` | `npm i -g typescript-language-server` | LSP JS/TS |
| `rust-analyzer` | via rustup | LSP Rust |
| `gopls` | `go install golang.org/x/tools/gopls@latest` | LSP Go |
| `psycopg2-binary` | `pip install psycopg2-binary` | SQL Studio - PostgreSQL |
| `pymysql` | `pip install pymysql` | SQL Studio - MySQL / MariaDB |
| `duckdb` | `pip install duckdb` | SQL Studio - DuckDB |
| `psutil` | `pip install psutil` | Monitor de CPU/RAM no gerenciador de processos |
| `websockets` | `pip install websockets` | Colaboração em tempo real, painéis de chat |
| `Pygments` | `pip install Pygments` | Exportação de código com highlight em HTML |
| `charset-normalizer` | `pip install charset-normalizer` | Detecção automática de encoding (senão usa `chardet` como fallback) |
| `chardet` | `pip install chardet` | Fallback de detecção de encoding. Arquivos UTF-8 e com BOM são reconhecidos sem nenhum dos dois; eles só ajudam com codificações antigas (Windows-1252, Shift-JIS etc.) |
| `py7zr` | `pip install py7zr` | Suporte a arquivos `.7z` no painel de arquivos |
| `rarfile` | `pip install rarfile` | Suporte a arquivos `.rar` no painel de arquivos |
| `pywinpty` | `pip install pywinpty` | Terminal PTY completo no Windows (senão usa `subprocess` simples) |
| `tomli` | `pip install tomli` | Parser TOML em Python < 3.11 (desnecessário em 3.11+) |

Nenhuma dessas ferramentas é obrigatória. O Codis funciona sem elas, mas recursos específicos ficam indisponíveis.

> **Lixeira:** Por padrão o Codis move os arquivos excluídos para `.codis_trash/`
> dentro do projeto. Um ícone na barra lateral permite restaurar ou excluir
> permanentemente os arquivos deletados.

---

## Matriz de Compatibilidade

### Python

| Versão | Suporte | Observação |
|---|---|---|
| 3.12.x | Oficial | Versão de desenvolvimento e CI |
| 3.13.x | Testado | CI executa em 3.13 a cada push |
| 3.11.x | Não suportado | f-strings com aspas aninhadas (PEP 701) requerem 3.12+ |
| 3.10.x e anteriores | Não suportado | - |
| PyPy | Não testado | Tkinter no PyPy tem comportamentos diferentes |

### Windows

| Versão | Arquitetura | Suporte | Binário oficial |
|---|---|---|---|
| Windows 11 | x64 | Sim | Sim |
| Windows 11 | ARM64 | Sim | Sim |
| Windows 10 (21H2+) | x64 | Sim | Sim |
| Windows 10 | x86 (32-bit) | Sim | Sim |
| Windows 10 < 21H2 | x64 | Parcial | (não testado sistematicamente) |
| Windows 8.1 e anteriores | - | Não | Não |

Requisitos: Python 3.12+ com Tkinter (incluso no instalador oficial) e Visual C++ Redistributable 2015–2022 (para algumas dependências opcionais).

### Linux

| Distribuição | Versão | Arquitetura | Suporte |
|---|---|---|---|
| Ubuntu | 22.04 LTS (Jammy) | x64 | Testado no CI |
| Ubuntu | 24.04 LTS (Noble) | x64, ARM64 | Testado no CI |
| Debian | 12 (Bookworm) | x64 | Sim |
| Fedora | 39+ | x64 | Sim |
| Arch Linux | Rolling | x64 | Sim |
| openSUSE Leap | 15.5+ | x64 | Não testado sistematicamente |
| Alpine Linux | - | - | musl libc incompatível com binário PyInstaller |

```bash
# Ubuntu / Debian
sudo apt install python3-tk python3.12 libx11-6 libxft2 libfontconfig1

# Fedora
sudo dnf install python3-tkinter python3.12 libX11 libXft fontconfig
```

**Display:** X11 tem suporte completo; Wayland funciona via XWayland com `GDK_BACKEND=x11`; Wayland puro (sem XWayland) não funciona, pois o Tkinter requer X11.

### macOS

| Versão | Arquitetura | Suporte | Binário oficial |
|---|---|---|---|
| macOS 14 Sonoma | ARM64 (Apple Silicon) | Sim | Sim |
| macOS 13 Ventura | ARM64 (Apple Silicon) | Sim | Sim |
| macOS 12 Monterey | ARM64 | Parcial | (não testado sistematicamente) |
| macOS (qualquer) | Intel x64 | Sem binário | Execute via Python local |
| macOS < 12 | - | Não | Não |

> **macOS Intel:** os runners `macos-13` (Intel) foram descontinuados pelo GitHub Actions em janeiro de 2025, portanto não há binário oficial para Intel. Usuários Intel podem compilar localmente com `pip install pyinstaller && python package_codis.py pyinstaller`.

Requisitos: `brew install python@3.12 tcl-tk`.

### Funcionalidades por plataforma

| Funcionalidade | Windows | Linux | macOS |
|---|---|---|---|
| Editor de código completo | Sim | Sim | Sim |
| Terminal integrado (PTY) | (com pywinpty) | Sim | Sim |
| Terminal integrado (subprocess) | (fallback) | (fallback) | (fallback) |
| Git panel completo | Sim | Sim | Sim |
| LSP (autocomplete, hover, etc.) | Sim | Sim | Sim |
| DAP (debug adapter) | Sim | Sim | Sim |
| File watcher (mudanças externas) | Sim | Sim | Sim |
| Lixeira nativa (send2trash) | Sim | Sim | Sim |
| DPI awareness automático | Sim | (parcial) | (parcial) |
| Notificações do sistema | (via messagebox) | (via messagebox) | (via messagebox) |
| Suporte a .rar / .7z | (com deps) | (com deps) | (com deps) |
| Player de vídeo (mpv/vlc) | (manual) | (manual) | (manual) |

> **Legenda:** Sim: suportado e testado · Parcial: funcional com limitações · Não: não suportado

---

## Instalação

```bash
# Clonar o repositório
git clone https://github.com/KillovSky/Codis.git
cd Codis

# Executar direto (sem nenhuma dependência extra)
python run.py

# Opcional: instalar pacotes que habilitam funcionalidades extras
pip install -r requirements.txt        # todos os opcionais
pip install send2trash                 # só a lixeira nativa
pip install Pillow markdown            # só K-UI + preview Markdown
```

> **Windows:** `pythonw run.py` (sem janela de console)  
> **Linux/macOS:** `python3 run.py`  
> **Alternativo:** `python -m src`

---

## Primeiro Uso - Wizard de Configuração

Na primeira execução, o **Wizard de Primeiro Uso** é exibido automaticamente, em 10 passos: boas-vindas, idioma, tela e interface, tema, fonte, recuo, recursos do editor, extras, voz e acessibilidade, e resumo.

**Os valores já vêm ajustados ao seu computador.** Antes de abrir, o Codis detecta:

| Detectado | Usado para |
|---|---|
| Idioma do sistema | Idioma da interface (um dos 14 disponíveis; `en` se não houver correspondência) |
| Modo claro/escuro e alto contraste | Tema (`fluent_light`, `fluent_dark` ou `high_contrast`) |
| Resolução, DPI e zoom do sistema | Tamanho da fonte do editor e escala da interface (modo automático) |
| Aumento de texto da acessibilidade | Tamanho da fonte e opção **Fonte grande na interface** |
| Fontes monoespaçadas instaladas | Fonte do editor (Cascadia Code, JetBrains Mono, Fira Code, Consolas, Menlo, DejaVu Sans Mono etc., conforme o sistema) |
| Preferência de menos animações | **Reduzir animações** |
| Memória e núcleos | Em máquinas com menos de 4 GB ou até 2 núcleos, minimapa e animações começam desligados |

O passo **Tela e interface** mostra o que foi detectado, permite escolher entre escala automática e manual e tem o botão **Usar valores recomendados**, que restaura tudo para a sugestão do sistema. Qualquer item não detectado cai no padrão do Codis, e todos os valores podem ser mudados nos passos seguintes.

Na janela do wizard, a rolagem funciona com o mouse no Windows, no macOS e no Linux; **Enter** ou **Alt+Direita** avança e **Alt+Esquerda** volta.

Após o wizard, as configurações são salvas em `~/.codis/config.json`. Para reexibir o wizard, delete `config.json` e reinicie o Codis.

---

## Abrindo via Linha de Comando

```bash
python run.py caminho/para/arquivo.py           # um arquivo
python run.py caminho/para/minha-pasta/         # workspace
python run.py arquivo1.py arquivo2.js           # múltiplos arquivos
```

---

## Tela de Boas-Vindas

Após o wizard (ou nas execuções seguintes), a **Tela de Boas-Vindas** exibe:

- Ações rápidas: Novo Arquivo, Abrir Arquivo, Abrir Pasta
- Lista de arquivos e pastas recentes (até 20 entradas armazenadas em `config.json`, mas a Welcome Screen exibe apenas as 12 mais recentes)
- Opção de clonar repositório Git diretamente

Com o **K-UI ativo**, a tela de boas-vindas transforma-se em um cosmos completo com sistema solar de arquivos, cada arquivo recente orbitando como planeta. Ver [K-UI](kui.md).

A tela pode ser reexibida a qualquer momento via **Ajuda → Tela de Boas-Vindas**.

---

## Estrutura de Diretórios

Ao iniciar, o Codis cria automaticamente em `~/.codis/`:

```
~/.codis/
├── config.json          ← Configurações do usuário
├── session.json         ← Sessão (arquivos abertos, workspace)
├── keybindings.json     ← Atalhos personalizados
├── plugins/             ← Plugins instalados
├── snippets/            ← Snippets personalizados por linguagem
├── themes/              ← Criado na inicialização, reservado para uso futuro (não escaneado automaticamente; temas customizados são registrados via plugin com `api.register_theme()`)
├── skills/              ← Skills de IA personalizadas (.md)
├── plugin_data/         ← Storage persistente por plugin
├── trash/               ← Pseudo-lixeira (usada quando send2trash ausente)
├── notes_*.txt          ← Notas de sessão por workspace
└── trusted_plugins.json ← Lista de plugins confiáveis
```

---

## Restauração de Sessão

A restauração automática está **desativada por padrão**. Para ativar:

1. Abra **Arquivo → Configurações** (`Ctrl+,`)
2. Ative a opção `session_restore`

Com ela ativa, o Codis reabrirá automaticamente o workspace e os arquivos da sessão anterior ao reiniciar, voltando para a aba que estava ativa (a escolha é feita pelo arquivo, então continua certa mesmo que alguma aba sem nome ou arquivo apagado mude as posições).

---

## Recuperação de Alterações Não Salvas

Independente da restauração de sessão, o Codis protege o que você digitou e ainda não salvou. A cada `recovery_interval` segundos (20 por padrão), os arquivos com alterações pendentes, **inclusive abas sem nome**, são copiados para `~/.codis/recovery/`. A cópia roda em segundo plano e só grava o que mudou.

- **Saída normal:** as cópias são apagadas. Ao salvar um arquivo, a cópia dele também some.
- **Queda, travamento ou falta de energia:** na próxima abertura o Codis mostra o diálogo **Recuperar alterações não salvas**, com os arquivos marcados. Você escolhe **Restaurar selecionados**, **Descartar tudo** ou **Agora não** (a oferta volta na próxima vez).
- **Nada é sobrescrito em silêncio:** o texto recuperado volta como alteração pendente, e o arquivo em disco só muda quando você salvar. Se o arquivo foi alterado por outra ferramenta depois da cópia, ou foi apagado, o conteúdo abre em uma aba nova com o sufixo "(recuperado)".
- Várias janelas do Codis podem ficar abertas ao mesmo tempo: cada uma guarda suas cópias separadas, e só as de processos que não existem mais são oferecidas para recuperação.
- Arquivos acima de 5 milhões de caracteres não são copiados, e o total guardado é limitado a 40 milhões.

Se você fechar o Codis depois de uma falha ao salvar (por exemplo, disco cheio) e escolher sair mesmo assim, as cópias são mantidas e oferecidas na próxima abertura em vez de apagadas.

Para desligar, defina `recovery_enabled` como `false` em **Configurações → Salvamento**.

---

## Executando os Testes

```bash
pip install pytest pytest-cov
pytest tests/ -v
pytest tests/ --cov=src --cov-report=term-missing
```

A suíte roda **headless** (sem display gráfico), adequada para CI/CD. Ver [tests/README.md](../tests/README.md) para documentação completa.

---

## Próximos Passos

- [Interface](interface.md) - conheça o layout completo da UI
- [Editor](editor.md) - recursos do editor de código
- [Atalhos](atalhos.md) - referência rápida de atalhos
- [K-UI](kui.md) - ative o modo visual holográfico
- [Temas](temas.md) - personalize a aparência
- [Configurações](configuracoes.md) - todas as opções disponíveis

---

## Modos Standalone

O Codis permite abrir qualquer módulo individualmente sem iniciar o editor completo. São **41 modos** disponíveis (mais 4 aliases).

```bash
# Subcomandos diretos (preferido)
python run.py sql              # SQL Studio
python run.py tasks            # Gerenciador de Tarefas (Kanban)
python run.py diff A.py B.py   # Diff Viewer
python run.py paint img.png    # Editor de Imagens
python run.py rest             # REST Client
python run.py regex            # Regex Playground
python run.py terminal .       # Terminal integrado
python run.py git .            # Painel Git
python run.py pip              # Gerenciador de Pacotes Pip
python run.py scratch          # Bloco de Notas (persistido)
python run.py flowchart src/   # Fluxograma AST Python
python run.py render doc.md    # Preview HTML/Markdown/SVG
python run.py stats src/       # Estatísticas de Código
python run.py pomodoro         # Timer Pomodoro
python run.py todo             # Lista de Tarefas Rápidas
python run.py output           # Painel de Output
python run.py processes        # Gerenciador de Processos
python run.py calculator       # Calculadora Científica (alias: calc)
python run.py clock            # Relógio / Alarmes / Cronômetro
python run.py calendar         # Calendário com Lembretes
python run.py env              # Variáveis de Ambiente
python run.py formatter        # Formatador JSON/YAML/TOML/XML
python run.py snippets         # Gerenciador de Snippets
python run.py color-picker     # Seletor de Cores
python run.py player           # Zen Media Player
python run.py accessibility    # Painel de Acessibilidade (alias: a11y)
python run.py plugins          # Gerenciador de Plugins
python run.py ssh              # Conexão SSH Remota
python run.py archive arq.zip  # Visualizador de ZIP/RAR/7z

# Também via python -m src
python -m src sql
python -m src paint

# Flags legadas (ainda funcionam)
python run.py --sql
python run.py --paint
```

Cada modo carrega apenas as dependências necessárias (tema, i18n, configuração) e abre uma janela autônoma. Fechar a janela encerra o processo.

→ [Documentação completa dos modos standalone](recursos-exclusivos.md#modos-standalone)
