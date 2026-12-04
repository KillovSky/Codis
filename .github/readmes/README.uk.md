<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Сучасний редактор коду, 100% Python + Tkinter - без Electron і Node, повністю налаштовуваний.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Сайт</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Почати</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Повна вікі</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Повідомити про помилку</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Обговорення</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · **Українська** · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Вікі та документація в репозиторії написані португальською мовою.

## Швидкий старт

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Вимоги:** Python 3.12+ з Tkinter (`sudo apt install python3-tk` в Ubuntu/Debian). У Windows `pythonw run.py` запускає програму без вікна консолі.

Не запускається? `python doctor.py` перевірить ваше середовище.

## Що таке Codis?

**Codis** - повноцінний настільний редактор коду, написаний з нуля на Python з Tkinter. Він показує, що сучасний і плавний інструмент розробки можна створити без Electron і Node.js.

### Можливості

- **Редактор:** 25 мов із підсвічуванням (розпізнається 48), автодоповнення, сніпети, мультикурсор, мінікарта, режим Vim
- **Інтерфейс:** 21 тема, панелі, що закріплюються, і K-UI - необов'язковий візуальний режим
- **Аналіз:** вбудовані лінтери та підтримка LSP (визначення, посилання, перейменування, підказки)
- **Git:** stage, commit, гілки, візуальний diff, blame у рядку та інтерактивний rebase
- **ШІ:** Anthropic, OpenAI, Gemini, Ollama та локальні моделі GGUF, із підтвердженням дій
- **SQL Studio і завдання:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban і планувальник
- **Живий чат:** IRC, XMPP, Matrix, Slack, Discord, Telegram та інші
- **Термінал:** кілька сесій, виявлені оболонки та вбудований Python
- **Плагіни:** API з пісочницею, магазин та імпорт розширень з інших редакторів
- **Інструменти:** REST-клієнт, Regex Playground, вибір кольору, Pomodoro та інше, зокрема як окремі програми


→ [Подробиці у вікі](../../wiki/Home.md)

## Автономні режими

Будь-яку панель можна відкрити окремо, не завантажуючи весь редактор:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Усі 41 режим](../../wiki/recursos-exclusivos.md#modos-standalone)

## Основні комбінації клавіш

| | |
|---|---|
| Палітра команд | `Ctrl+Shift+P` |
| Швидке відкриття | `Ctrl+P` |
| Пошук у файлах | `Ctrl+Shift+F` |
| Термінал | `` Ctrl+` `` |
| Живий чат | `Ctrl+Alt+L` |
| Режим Zen | `Ctrl+Alt+Z` |
| Режим Vim | `Ctrl+Alt+V` |

→ [Повний список комбінацій клавіш](../../wiki/atalhos.md)

## Документація

Документація міститься в [`wiki/`](../../wiki/Home.md) і також опублікована на [сайті](https://killovsky.github.io/Codis/). Почніть із розділів [Перші кроки](../../wiki/primeiros-passos.md), [Інтерфейс](../../wiki/interface.md) та [FAQ](../../wiki/faq.md).

Проєкт: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Участь у проєкті

Ми раді будь-якому внеску, особливо **перекладам**, **темам**, **тестам** і **плагінам**. Див. [посібник для учасників](../../CONTRIBUTING.md) та [Issues](https://github.com/KillovSky/Codis/issues).

## Ліцензія

Поширюється за ліцензією **MIT**. Див. [LICENSE](../../LICENSE).

## Про використання ШІ

Проєкт розроблено із застосуванням метапрограмування за участі ШІ (Llama 3.1, DeepSeek R1 і Qwen 3.5). Кожну запропоновану зміну коду, рефакторинг і переклад перевірила людина, перш ніж їх застосували.

## Про переклади

PT-BR та EN - основні мови; решту перекладено автоматично, тож можливі неточності. Виправлення вітаються.

---

<div align="center">

Зроблено з ♥ - <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Поставте зірку, якщо Codis був корисним!</a>

</div>
