<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Moderne code-editor, 100% Python + Tkinter - zonder Electron, zonder Node, volledig aanpasbaar.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Website</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Aan de slag</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Volledige wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Bug melden</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discussies</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · **Nederlands** · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> De wiki en de documentatie in de repository zijn in het Portugees geschreven.

## Snelstart

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Vereisten:** Python 3.12+ met Tkinter (`sudo apt install python3-tk` op Ubuntu/Debian). Op Windows start `pythonw run.py` zonder consolevenster.

Problemen bij het starten? `python doctor.py` controleert je omgeving.

## Wat is Codis?

**Codis** is een volledige desktop code-editor, vanaf nul geschreven in Python met Tkinter. Het laat zien dat je een moderne, vloeiende ontwikkeltool kunt bouwen zonder Electron of Node.js.

### Hoogtepunten

- **Editor:** 25 talen met syntaxiskleuring (48 herkend), automatisch aanvullen, snippets, multi-cursor, minimap, Vim-modus
- **Interface:** 21 thema's, aanpasbare panelen en K-UI, een optionele visuele modus
- **Analyse:** native linters en LSP-integratie (definitie, verwijzingen, hernoemen, hover)
- **Git:** stage, commit, branches, visuele diff, inline blame en interactieve rebase
- **AI:** Anthropic, OpenAI, Gemini, Ollama en lokale GGUF-modellen, met goedkeuring van tools
- **SQL Studio en Taken:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban en planner
- **Live chat:** IRC, XMPP, Matrix, Slack, Discord, Telegram en meer
- **Terminal:** meerdere sessies, gedetecteerde shells en interne Python
- **Plugins:** API met sandbox, store en import van extensies uit andere editors
- **Tools:** REST Client, Regex Playground, kleurkiezer, Pomodoro en meer, ook als losse programma's


→ [Details in de wiki](../../wiki/Home.md)

## Standalone-modi

Elk paneel kan los worden geopend, zonder de hele editor te laden:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Alle 41 modi](../../wiki/recursos-exclusivos.md#modos-standalone)

## Belangrijke sneltoetsen

| | |
|---|---|
| Opdrachtenpalet | `Ctrl+Shift+P` |
| Snel openen | `Ctrl+P` |
| Zoeken in bestanden | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Live chat | `Ctrl+Alt+L` |
| Zen-modus | `Ctrl+Alt+Z` |
| Vim-modus | `Ctrl+Alt+V` |

→ [Volledig overzicht van sneltoetsen](../../wiki/atalhos.md)

## Documentatie

De documentatie staat in [`wiki/`](../../wiki/Home.md) en is ook gepubliceerd op de [website](https://killovsky.github.io/Codis/). Begin met [Aan de slag](../../wiki/primeiros-passos.md), [Interface](../../wiki/interface.md) en de [FAQ](../../wiki/faq.md).

Project: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Bijdragen

Bijdragen zijn welkom, vooral **vertalingen**, **thema's**, **tests** en **plugins**. Zie de [Bijdragegids](../../CONTRIBUTING.md) en de [Issues](https://github.com/KillovSky/Codis/issues).

## Licentie

Uitgebracht onder de **MIT**-licentie. Zie [LICENSE](../../LICENSE).

## Over het gebruik van AI

Het project is ontwikkeld met AI-ondersteunde meta-programmering (Llama 3.1, DeepSeek R1 en Qwen 3.5). Elke voorgestelde codewijziging, refactoring of vertaling is door een persoon beoordeeld voordat ze werd toegepast.

## Over de vertalingen

PT-BR en EN zijn de referentietalen; de overige gebruiken automatische vertaling en kunnen onnauwkeurigheden bevatten. Correcties zijn welkom.

---

<div align="center">

Gemaakt met ♥ door <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Geef een ster als Codis nuttig was!</a>

</div>
