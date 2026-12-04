<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Nowoczesny edytor kodu, 100% Python + Tkinter - bez Electrona i Node, w pełni konfigurowalny.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Strona</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Zacznij</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Pełna wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Zgłoś błąd</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Dyskusje</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · **Polski** · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Wiki i dokumentacja w repozytorium są napisane po portugalsku.

## Szybki start

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Wymagania:** Python 3.12+ z Tkinter (`sudo apt install python3-tk` w Ubuntu/Debian). W systemie Windows `pythonw run.py` uruchamia program bez okna konsoli.

Problemy z uruchomieniem? `python doctor.py` sprawdzi Twoje środowisko.

## Czym jest Codis?

**Codis** to kompletny edytor kodu na komputery, napisany od zera w Pythonie z Tkinter. Pokazuje, że nowoczesne i płynne narzędzie programistyczne można zbudować bez Electrona i Node.js.

### Najważniejsze cechy

- **Edytor:** 25 języków z podświetlaniem (48 rozpoznawanych), autouzupełnianie, snippety, wiele kursorów, minimapa, tryb Vim
- **Interfejs:** 21 motywów, dokowane panele i K-UI, opcjonalny tryb wizualny
- **Analiza:** natywne lintery i integracja z LSP (definicja, odwołania, zmiana nazwy, hover)
- **Git:** stage, commit, gałęzie, wizualny diff, blame w linii i interaktywny rebase
- **AI:** Anthropic, OpenAI, Gemini, Ollama i lokalne modele GGUF, z zatwierdzaniem narzędzi
- **SQL Studio i Zadania:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban i harmonogram
- **Czat na żywo:** IRC, XMPP, Matrix, Slack, Discord, Telegram i inne
- **Terminal:** wiele sesji, wykryte powłoki i wewnętrzny Python
- **Wtyczki:** API z sandboxem, sklep i import rozszerzeń z innych edytorów
- **Narzędzia:** REST Client, Regex Playground, próbnik kolorów, Pomodoro i więcej, także jako samodzielne programy


→ [Szczegóły w wiki](../../wiki/Home.md)

## Tryby samodzielne

Każdy panel można otworzyć osobno, bez ładowania całego edytora:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Wszystkie 41 trybów](../../wiki/recursos-exclusivos.md#modos-standalone)

## Podstawowe skróty

| | |
|---|---|
| Paleta poleceń | `Ctrl+Shift+P` |
| Szybkie otwieranie | `Ctrl+P` |
| Szukaj w plikach | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Czat na żywo | `Ctrl+Alt+L` |
| Tryb Zen | `Ctrl+Alt+Z` |
| Tryb Vim | `Ctrl+Alt+V` |

→ [Pełna lista skrótów](../../wiki/atalhos.md)

## Dokumentacja

Dokumentacja znajduje się w [`wiki/`](../../wiki/Home.md) i jest też opublikowana na [stronie projektu](https://killovsky.github.io/Codis/). Zacznij od [Pierwszych kroków](../../wiki/primeiros-passos.md), [Interfejsu](../../wiki/interface.md) i [FAQ](../../wiki/faq.md).

Projekt: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Współpraca

Wkład jest mile widziany, zwłaszcza **tłumaczenia**, **motywy**, **testy** i **wtyczki**. Zobacz [Przewodnik dla współtwórców](../../CONTRIBUTING.md) i [Issues](https://github.com/KillovSky/Codis/issues).

## Licencja

Wydano na licencji **MIT**. Zobacz [LICENSE](../../LICENSE).

## O użyciu AI

Projekt powstał z użyciem metaprogramowania wspomaganego przez AI (Llama 3.1, DeepSeek R1 i Qwen 3.5). Każda sugerowana zmiana kodu, refaktoryzacja i tłumaczenie została sprawdzona przez człowieka przed zastosowaniem.

## O tłumaczeniach

PT-BR i EN są językami referencyjnymi; pozostałe korzystają z tłumaczenia maszynowego i mogą zawierać nieścisłości. Poprawki są mile widziane.

---

<div align="center">

Stworzone z ♥ przez <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Zostaw gwiazdkę, jeśli Codis Ci się przydał!</a>

</div>
