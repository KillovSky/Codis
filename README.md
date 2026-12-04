<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Editor de código moderno, 100% Python + Tkinter - sem Electron, sem Node, customizável.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=versão" alt="versão"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licença-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussões" alt="discussões"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Site Oficial</strong></a> ·
  <a href="wiki/primeiros-passos.md"><strong>Começar agora</strong></a> ·
  <a href="wiki/Home.md"><strong>Wiki completa</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Reportar bug</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discussões</strong></a>
</p>

**Português** · [English](.github/readmes/README.en.md) · [Español](.github/readmes/README.es.md) · [Français](.github/readmes/README.fr.md) · [Deutsch](.github/readmes/README.de.md) · [Italiano](.github/readmes/README.it.md) · [Nederlands](.github/readmes/README.nl.md) · [Polski](.github/readmes/README.pl.md) · [Русский](.github/readmes/README.ru.md) · [Українська](.github/readmes/README.uk.md) · [Türkçe](.github/readmes/README.tr.md) · [简体中文](.github/readmes/README.zh-CN.md) · [日本語](.github/readmes/README.ja.md) · [한국어](.github/readmes/README.ko.md)

</div>

---

## Início Rápido

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # opcional
python run.py
```

**Requisito:** Python 3.12+ com Tkinter (`sudo apt install python3-tk` no Ubuntu/Debian). No Windows, use `pythonw run.py` para abrir sem console.

Problemas para rodar? `python doctor.py` diagnostica o ambiente.

## O que é o Codis?

O **Codis** é um editor de código desktop completo, escrito do zero em Python com Tkinter. A proposta é mostrar que dá para construir uma ferramenta de desenvolvimento moderna e fluida sem Electron nem Node.js.

### Destaques

- **Editor:** 25 linguagens com highlight (48 reconhecidas), autocomplete, snippets, multi-cursor, minimap, Vim Mode
- **Interface:** 21 temas, painéis acopláveis e o K-UI, um modo visual opcional
- **Análise:** linters nativos e integração LSP (definição, referências, rename, hover)
- **Git:** stage, commit, branches, diff visual, blame inline e rebase interativo
- **IA:** Anthropic, OpenAI, Gemini, Ollama e modelos GGUF locais, com aprovação de ferramentas
- **SQL Studio e Tarefas:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban e agendador
- **Chat ao Vivo:** IRC, XMPP, Matrix, Slack, Discord, Telegram e outros
- **Terminal:** várias sessões, shells detectados e Python interno
- **Plugins:** API com sandbox, loja e importação de extensões de outros editores
- **Ferramentas:** REST Client, Regex Playground, Color Picker, Pomodoro e mais, também como programas independentes


→ [Detalhes na wiki](wiki/Home.md)

## Modos Standalone

Qualquer painel pode abrir sozinho, sem carregar o editor completo:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Todos os 41 modos](wiki/recursos-exclusivos.md#modos-standalone)

## Atalhos Essenciais

| | |
|---|---|
| Paleta de Comandos | `Ctrl+Shift+P` |
| Abertura Rápida | `Ctrl+P` |
| Buscar em arquivos | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Chat ao Vivo | `Ctrl+Alt+L` |
| Modo Zen | `Ctrl+Alt+Z` |
| Modo Vim | `Ctrl+Alt+V` |

→ [Referência completa de atalhos](wiki/atalhos.md)

## Documentação

A documentação vive em [`wiki/`](wiki/Home.md), também publicada no [site oficial](https://killovsky.github.io/Codis/). Comece por [Primeiros Passos](wiki/primeiros-passos.md), [Interface](wiki/interface.md) e [FAQ](wiki/faq.md).

Projeto: [CHANGELOG](CHANGELOG.md) · [ROADMAP](ROADMAP.md) · [CONTRIBUTING](CONTRIBUTING.md) · [SECURITY](SECURITY.md)

## Contribuindo

Contribuições são bem-vindas, em especial **traduções**, **temas**, **testes** e **plugins**. Veja o [Guia de Contribuição](CONTRIBUTING.md) e as [Issues](https://github.com/KillovSky/Codis/issues).

## Licença

Distribuído sob a licença **MIT**. Veja [LICENSE](LICENSE).

## Sobre o uso de IA

O projeto foi desenvolvido com meta-programação assistida por IA (Llama 3.1, DeepSeek R1 e Qwen 3.5). Todo código, refatoração ou tradução sugerido foi revisado por uma pessoa antes de ser aplicado.

## Sobre as traduções

PT-BR e EN são os idiomas de referência; os demais usam tradução automática e podem conter imprecisões. Correções são bem-vindas.

---

<div align="center">

Feito com ♥ por <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Dê uma estrela se o Codis foi útil!</a>

</div>
