<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Moderner Code-Editor, 100 % Python + Tkinter - ohne Electron, ohne Node, frei anpassbar.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Website</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Loslegen</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Vollständiges Wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Fehler melden</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Diskussionen</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · **Deutsch** · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Das Wiki und die Dokumentation im Repository sind auf Portugiesisch verfasst.

## Schnellstart

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Voraussetzung:** Python 3.12+ mit Tkinter (`sudo apt install python3-tk` unter Ubuntu/Debian). Unter Windows startet `pythonw run.py` ohne Konsolenfenster.

Probleme beim Start? `python doctor.py` prüft Ihre Umgebung.

## Was ist Codis?

**Codis** ist ein vollständiger Desktop-Code-Editor, von Grund auf in Python mit Tkinter geschrieben. Er zeigt, dass sich ein modernes, flüssiges Entwicklungswerkzeug auch ohne Electron und Node.js bauen lässt.

### Highlights

- **Editor:** 25 Sprachen mit Syntaxhervorhebung (48 erkannt), Autovervollständigung, Snippets, Mehrfachcursor, Minimap, Vim-Modus
- **Oberfläche:** 21 Themes, andockbare Panels und K-UI, ein optionaler visueller Modus
- **Analyse:** native Linter und LSP-Integration (Definition, Referenzen, Umbenennen, Hover)
- **Git:** Stage, Commit, Branches, visuelles Diff, Inline-Blame und interaktiver Rebase
- **KI:** Anthropic, OpenAI, Gemini, Ollama und lokale GGUF-Modelle, mit Freigabe für Werkzeuge
- **SQL Studio und Aufgaben:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban und Planer
- **Live-Chat:** IRC, XMPP, Matrix, Slack, Discord, Telegram und mehr
- **Terminal:** mehrere Sitzungen, erkannte Shells und internes Python
- **Plugins:** API mit Sandbox, Store und Import von Erweiterungen anderer Editoren
- **Werkzeuge:** REST-Client, Regex Playground, Farbwähler, Pomodoro und mehr, auch als eigenständige Programme


→ [Details im Wiki](../../wiki/Home.md)

## Eigenständige Modi

Jedes Panel lässt sich einzeln starten, ohne den ganzen Editor zu laden:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Alle 41 Modi](../../wiki/recursos-exclusivos.md#modos-standalone)

## Wichtige Tastenkürzel

| | |
|---|---|
| Befehlspalette | `Ctrl+Shift+P` |
| Schnellöffnen | `Ctrl+P` |
| In Dateien suchen | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Live-Chat | `Ctrl+Alt+L` |
| Zen-Modus | `Ctrl+Alt+Z` |
| Vim-Modus | `Ctrl+Alt+V` |

→ [Vollständige Übersicht der Tastenkürzel](../../wiki/atalhos.md)

## Dokumentation

Die Dokumentation liegt in [`wiki/`](../../wiki/Home.md) und ist auch auf der [Website](https://killovsky.github.io/Codis/) veröffentlicht. Beginnen Sie mit [Erste Schritte](../../wiki/primeiros-passos.md), [Oberfläche](../../wiki/interface.md) und den [FAQ](../../wiki/faq.md).

Projekt: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Mitwirken

Beiträge sind willkommen, besonders **Übersetzungen**, **Themes**, **Tests** und **Plugins**. Siehe den [Leitfaden für Beiträge](../../CONTRIBUTING.md) und die [Issues](https://github.com/KillovSky/Codis/issues).

## Lizenz

Veröffentlicht unter der **MIT**-Lizenz. Siehe [LICENSE](../../LICENSE).

## Zum Einsatz von KI

Das Projekt wurde mit KI-gestützter Meta-Programmierung entwickelt (Llama 3.1, DeepSeek R1 und Qwen 3.5). Jeder vorgeschlagene Code, jede Refaktorierung und jede Übersetzung wurde vor der Übernahme von einer Person geprüft.

## Zu den Übersetzungen

PT-BR und EN sind die Referenzsprachen; die übrigen nutzen maschinelle Übersetzung und können Ungenauigkeiten enthalten. Korrekturen sind willkommen.

---

<div align="center">

Mit ♥ gemacht von <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Geben Sie einen Stern, wenn Codis nützlich war!</a>

</div>
