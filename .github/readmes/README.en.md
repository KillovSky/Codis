<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>A modern code editor, 100% Python + Tkinter - no Electron, no Node, fully customizable.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Website</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Get started</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Full wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Report a bug</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discussions</strong></a>
</p>

[Português](../../README.md) · **English** · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> The wiki and the in-repository documentation are written in Portuguese.

## Quick Start

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Requirements:** Python 3.12+ with Tkinter (`sudo apt install python3-tk` on Ubuntu/Debian). On Windows, use `pythonw run.py` to start without a console window.

Trouble running it? `python doctor.py` checks your environment.

## What is Codis?

**Codis** is a full desktop code editor written from scratch in Python with Tkinter. It shows that a modern, fluid development tool can be built without Electron or Node.js.

### Highlights

- **Editor:** 25 languages with syntax highlighting (48 recognized), autocomplete, snippets, multi-cursor, minimap, Vim Mode
- **Interface:** 21 themes, dockable panels and K-UI, an optional visual mode
- **Analysis:** native linters and LSP integration (definition, references, rename, hover)
- **Git:** stage, commit, branches, visual diff, inline blame and interactive rebase
- **AI:** Anthropic, OpenAI, Gemini, Ollama and local GGUF models, with tool approval
- **SQL Studio and Tasks:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban and a scheduler
- **Live Chat:** IRC, XMPP, Matrix, Slack, Discord, Telegram and more
- **Terminal:** multiple sessions, detected shells and an internal Python
- **Plugins:** sandboxed API, a store and import of extensions from other editors
- **Tools:** REST Client, Regex Playground, Color Picker, Pomodoro and more, also as standalone programs


→ [Details in the wiki](../../wiki/Home.md)

## Standalone Modes

Any panel can run on its own, without loading the full editor:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [All 41 modes](../../wiki/recursos-exclusivos.md#modos-standalone)

## Essential Shortcuts

| | |
|---|---|
| Command Palette | `Ctrl+Shift+P` |
| Quick Open | `Ctrl+P` |
| Search in files | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Live Chat | `Ctrl+Alt+L` |
| Zen Mode | `Ctrl+Alt+Z` |
| Vim Mode | `Ctrl+Alt+V` |

→ [Full shortcut reference](../../wiki/atalhos.md)

## Documentation

The documentation lives in [`wiki/`](../../wiki/Home.md) and is also published on the [website](https://killovsky.github.io/Codis/). Start with [Getting Started](../../wiki/primeiros-passos.md), [Interface](../../wiki/interface.md) and the [FAQ](../../wiki/faq.md).

Project: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Contributing

Contributions are welcome, especially **translations**, **themes**, **tests** and **plugins**. See the [Contributing Guide](../../CONTRIBUTING.md) and the [Issues](https://github.com/KillovSky/Codis/issues).

## License

Released under the **MIT** license. See [LICENSE](../../LICENSE).

## About the use of AI

The project was built with AI-assisted meta-programming (Llama 3.1, DeepSeek R1 and Qwen 3.5). Every suggested change, refactor or translation was reviewed by a person before being applied.

## About the translations

PT-BR and EN are the reference languages; the others use machine translation and may contain inaccuracies. Corrections are welcome.

---

<div align="center">

Made with ♥ by <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Give it a star if Codis was useful!</a>

</div>
