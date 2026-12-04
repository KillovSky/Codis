<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Editor de código moderno, 100% Python + Tkinter - sin Electron, sin Node, totalmente personalizable.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Sitio web</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Empezar</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Wiki completa</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Reportar un error</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discusiones</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · **Español** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> La wiki y la documentación del repositorio están escritas en portugués.

## Inicio rápido

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Requisitos:** Python 3.12+ con Tkinter (`sudo apt install python3-tk` en Ubuntu/Debian). En Windows, usa `pythonw run.py` para abrirlo sin consola.

¿Problemas para ejecutarlo? `python doctor.py` diagnostica tu entorno.

## ¿Qué es Codis?

**Codis** es un editor de código de escritorio completo, escrito desde cero en Python con Tkinter. Demuestra que se puede crear una herramienta de desarrollo moderna y fluida sin Electron ni Node.js.

### Características

- **Editor:** 25 lenguajes con resaltado (48 reconocidos), autocompletado, snippets, multicursor, minimapa, modo Vim
- **Interfaz:** 21 temas, paneles acoplables y K-UI, un modo visual opcional
- **Análisis:** linters nativos e integración LSP (definición, referencias, renombrar, hover)
- **Git:** stage, commit, ramas, diff visual, blame en línea y rebase interactivo
- **IA:** Anthropic, OpenAI, Gemini, Ollama y modelos GGUF locales, con aprobación de herramientas
- **SQL Studio y Tareas:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban y programador de tareas
- **Chat en vivo:** IRC, XMPP, Matrix, Slack, Discord, Telegram y más
- **Terminal:** varias sesiones, shells detectados y Python interno
- **Plugins:** API con sandbox, tienda e importación de extensiones de otros editores
- **Herramientas:** REST Client, Regex Playground, selector de color, Pomodoro y más, también como programas independientes


→ [Detalles en la wiki](../../wiki/Home.md)

## Modos independientes

Cualquier panel puede abrirse por separado, sin cargar el editor completo:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Los 41 modos](../../wiki/recursos-exclusivos.md#modos-standalone)

## Atajos esenciales

| | |
|---|---|
| Paleta de comandos | `Ctrl+Shift+P` |
| Apertura rápida | `Ctrl+P` |
| Buscar en archivos | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Chat en vivo | `Ctrl+Alt+L` |
| Modo Zen | `Ctrl+Alt+Z` |
| Modo Vim | `Ctrl+Alt+V` |

→ [Referencia completa de atajos](../../wiki/atalhos.md)

## Documentación

La documentación está en [`wiki/`](../../wiki/Home.md) y también se publica en el [sitio web](https://killovsky.github.io/Codis/). Empieza por [Primeros pasos](../../wiki/primeiros-passos.md), [Interfaz](../../wiki/interface.md) y las [FAQ](../../wiki/faq.md).

Proyecto: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Contribuir

Las contribuciones son bienvenidas, sobre todo **traducciones**, **temas**, **pruebas** y **plugins**. Consulta la [Guía de contribución](../../CONTRIBUTING.md) y las [Issues](https://github.com/KillovSky/Codis/issues).

## Licencia

Distribuido bajo la licencia **MIT**. Consulta [LICENSE](../../LICENSE).

## Sobre el uso de IA

El proyecto se desarrolló con metaprogramación asistida por IA (Llama 3.1, DeepSeek R1 y Qwen 3.5). Cada cambio, refactorización o traducción sugerida fue revisada por una persona antes de aplicarse.

## Sobre las traducciones

PT-BR y EN son los idiomas de referencia; los demás usan traducción automática y pueden contener imprecisiones. Las correcciones son bienvenidas.

---

<div align="center">

Hecho con ♥ por <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">¡Dale una estrella si Codis te resultó útil!</a>

</div>
