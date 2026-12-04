<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Editor di codice moderno, 100% Python + Tkinter - senza Electron, senza Node, completamente personalizzabile.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Sito ufficiale</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Inizia</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Wiki completa</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Segnala un bug</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discussioni</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Italiano** · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> La wiki e la documentazione del repository sono scritte in portoghese.

## Avvio rapido

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Requisiti:** Python 3.12+ con Tkinter (`sudo apt install python3-tk` su Ubuntu/Debian). Su Windows usa `pythonw run.py` per avviarlo senza console.

Problemi all'avvio? `python doctor.py` diagnostica il tuo ambiente.

## Che cos'è Codis?

**Codis** è un editor di codice desktop completo, scritto da zero in Python con Tkinter. Dimostra che si può realizzare uno strumento di sviluppo moderno e fluido senza Electron né Node.js.

### Punti di forza

- **Editor:** 25 linguaggi con evidenziazione (48 riconosciuti), autocompletamento, snippet, multi-cursore, minimappa, modalità Vim
- **Interfaccia:** 21 temi, pannelli ancorabili e K-UI, una modalità visiva opzionale
- **Analisi:** linter nativi e integrazione LSP (definizione, riferimenti, rinomina, hover)
- **Git:** stage, commit, branch, diff visivo, blame inline e rebase interattivo
- **IA:** Anthropic, OpenAI, Gemini, Ollama e modelli GGUF locali, con approvazione degli strumenti
- **SQL Studio e Attività:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban e pianificatore
- **Chat dal vivo:** IRC, XMPP, Matrix, Slack, Discord, Telegram e altro
- **Terminale:** più sessioni, shell rilevate e Python interno
- **Plugin:** API con sandbox, store e importazione di estensioni di altri editor
- **Strumenti:** REST Client, Regex Playground, selettore colori, Pomodoro e altro, anche come programmi indipendenti


→ [Dettagli nella wiki](../../wiki/Home.md)

## Modalità standalone

Ogni pannello può aprirsi da solo, senza caricare l'intero editor:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Tutte le 41 modalità](../../wiki/recursos-exclusivos.md#modos-standalone)

## Scorciatoie essenziali

| | |
|---|---|
| Riquadro comandi | `Ctrl+Shift+P` |
| Apertura rapida | `Ctrl+P` |
| Cerca nei file | `Ctrl+Shift+F` |
| Terminale | `` Ctrl+` `` |
| Chat dal vivo | `Ctrl+Alt+L` |
| Modalità Zen | `Ctrl+Alt+Z` |
| Modalità Vim | `Ctrl+Alt+V` |

→ [Riferimento completo delle scorciatoie](../../wiki/atalhos.md)

## Documentazione

La documentazione si trova in [`wiki/`](../../wiki/Home.md) ed è pubblicata anche sul [sito ufficiale](https://killovsky.github.io/Codis/). Parti da [Primi passi](../../wiki/primeiros-passos.md), [Interfaccia](../../wiki/interface.md) e [FAQ](../../wiki/faq.md).

Progetto: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Contribuire

I contributi sono benvenuti, soprattutto **traduzioni**, **temi**, **test** e **plugin**. Consulta la [Guida al contributo](../../CONTRIBUTING.md) e le [Issues](https://github.com/KillovSky/Codis/issues).

## Licenza

Distribuito con licenza **MIT**. Vedi [LICENSE](../../LICENSE).

## Sull'uso dell'IA

Il progetto è stato sviluppato con meta-programmazione assistita da IA (Llama 3.1, DeepSeek R1 e Qwen 3.5). Ogni suggerimento di codice, refactoring o traduzione è stato rivisto da una persona prima di essere applicato.

## Sulle traduzioni

PT-BR ed EN sono le lingue di riferimento; le altre usano la traduzione automatica e possono contenere imprecisioni. Le correzioni sono benvenute.

---

<div align="center">

Fatto con ♥ da <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Metti una stella se Codis ti è stato utile!</a>

</div>
