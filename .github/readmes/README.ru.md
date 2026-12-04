<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Современный редактор кода, 100% Python + Tkinter - без Electron и Node, полностью настраиваемый.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Сайт</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Начать</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Полная вики</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Сообщить об ошибке</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Обсуждения</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · **Русский** · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Вики и документация в репозитории написаны на португальском языке.

## Быстрый старт

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Требования:** Python 3.12+ с Tkinter (`sudo apt install python3-tk` в Ubuntu/Debian). В Windows `pythonw run.py` запускает программу без окна консоли.

Не запускается? `python doctor.py` проверит ваше окружение.

## Что такое Codis?

**Codis** - полноценный настольный редактор кода, написанный с нуля на Python с Tkinter. Он показывает, что современный и плавный инструмент разработки можно создать без Electron и Node.js.

### Возможности

- **Редактор:** 25 языков с подсветкой (распознаётся 48), автодополнение, сниппеты, мультикурсор, миникарта, режим Vim
- **Интерфейс:** 21 тема, закрепляемые панели и K-UI - необязательный визуальный режим
- **Анализ:** встроенные линтеры и поддержка LSP (определение, ссылки, переименование, подсказки)
- **Git:** stage, commit, ветки, визуальный diff, blame в строке и интерактивный rebase
- **ИИ:** Anthropic, OpenAI, Gemini, Ollama и локальные модели GGUF, с подтверждением действий
- **SQL Studio и задачи:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban и планировщик
- **Живой чат:** IRC, XMPP, Matrix, Slack, Discord, Telegram и другие
- **Терминал:** несколько сессий, найденные оболочки и встроенный Python
- **Плагины:** API с песочницей, магазин и импорт расширений из других редакторов
- **Инструменты:** REST-клиент, Regex Playground, выбор цвета, Pomodoro и другое, в том числе как отдельные программы


→ [Подробности в вики](../../wiki/Home.md)

## Автономные режимы

Любую панель можно открыть отдельно, не загружая весь редактор:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Все 41 режим](../../wiki/recursos-exclusivos.md#modos-standalone)

## Основные сочетания клавиш

| | |
|---|---|
| Палитра команд | `Ctrl+Shift+P` |
| Быстрое открытие | `Ctrl+P` |
| Поиск по файлам | `Ctrl+Shift+F` |
| Терминал | `` Ctrl+` `` |
| Живой чат | `Ctrl+Alt+L` |
| Режим Zen | `Ctrl+Alt+Z` |
| Режим Vim | `Ctrl+Alt+V` |

→ [Полный список сочетаний клавиш](../../wiki/atalhos.md)

## Документация

Документация находится в [`wiki/`](../../wiki/Home.md) и также опубликована на [сайте](https://killovsky.github.io/Codis/). Начните с разделов [Первые шаги](../../wiki/primeiros-passos.md), [Интерфейс](../../wiki/interface.md) и [FAQ](../../wiki/faq.md).

Проект: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Участие в проекте

Мы рады любому вкладу, особенно **переводам**, **темам**, **тестам** и **плагинам**. См. [руководство для участников](../../CONTRIBUTING.md) и [Issues](https://github.com/KillovSky/Codis/issues).

## Лицензия

Распространяется по лицензии **MIT**. См. [LICENSE](../../LICENSE).

## Об использовании ИИ

Проект разработан с помощью метапрограммирования с участием ИИ (Llama 3.1, DeepSeek R1 и Qwen 3.5). Каждое предложенное изменение кода, рефакторинг и перевод были проверены человеком перед применением.

## О переводах

PT-BR и EN - основные языки; остальные переведены автоматически и могут содержать неточности. Исправления приветствуются.

---

<div align="center">

Сделано с ♥ - <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Поставьте звезду, если Codis оказался полезен!</a>

</div>
