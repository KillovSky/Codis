<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Éditeur de code moderne, 100 % Python + Tkinter - sans Electron, sans Node, entièrement personnalisable.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Site officiel</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Commencer</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Wiki complet</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Signaler un bug</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Discussions</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · **Français** · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Le wiki et la documentation du dépôt sont rédigés en portugais.

## Démarrage rapide

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Prérequis :** Python 3.12+ avec Tkinter (`sudo apt install python3-tk` sous Ubuntu/Debian). Sous Windows, utilisez `pythonw run.py` pour lancer sans console.

Un problème au lancement ? `python doctor.py` diagnostique votre environnement.

## Qu'est-ce que Codis ?

**Codis** est un éditeur de code de bureau complet, écrit de zéro en Python avec Tkinter. Il montre qu'on peut construire un outil de développement moderne et fluide sans Electron ni Node.js.

### Points forts

- **Éditeur :** 25 langages avec coloration (48 reconnus), autocomplétion, snippets, multi-curseurs, minimap, mode Vim
- **Interface :** 21 thèmes, panneaux ancrables et K-UI, un mode visuel optionnel
- **Analyse :** linters natifs et intégration LSP (définition, références, renommage, survol)
- **Git :** stage, commit, branches, diff visuel, blame en ligne et rebase interactif
- **IA :** Anthropic, OpenAI, Gemini, Ollama et modèles GGUF locaux, avec validation des outils
- **SQL Studio et Tâches :** SQLite, PostgreSQL, MySQL, DuckDB, Kanban et planificateur
- **Chat en direct :** IRC, XMPP, Matrix, Slack, Discord, Telegram et plus
- **Terminal :** plusieurs sessions, shells détectés et Python interne
- **Plugins :** API avec sandbox, boutique et import d'extensions d'autres éditeurs
- **Outils :** REST Client, Regex Playground, sélecteur de couleur, Pomodoro et plus, aussi en programmes autonomes


→ [Détails dans le wiki](../../wiki/Home.md)

## Modes autonomes

N'importe quel panneau peut s'ouvrir seul, sans charger tout l'éditeur :

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [Les 41 modes](../../wiki/recursos-exclusivos.md#modos-standalone)

## Raccourcis essentiels

| | |
|---|---|
| Palette de commandes | `Ctrl+Shift+P` |
| Ouverture rapide | `Ctrl+P` |
| Rechercher dans les fichiers | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Chat en direct | `Ctrl+Alt+L` |
| Mode Zen | `Ctrl+Alt+Z` |
| Mode Vim | `Ctrl+Alt+V` |

→ [Référence complète des raccourcis](../../wiki/atalhos.md)

## Documentation

La documentation se trouve dans [`wiki/`](../../wiki/Home.md) et est aussi publiée sur le [site officiel](https://killovsky.github.io/Codis/). Commencez par [Premiers pas](../../wiki/primeiros-passos.md), [Interface](../../wiki/interface.md) et la [FAQ](../../wiki/faq.md).

Projet: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Contribuer

Les contributions sont les bienvenues, surtout les **traductions**, **thèmes**, **tests** et **plugins**. Consultez le [Guide de contribution](../../CONTRIBUTING.md) et les [Issues](https://github.com/KillovSky/Codis/issues).

## Licence

Distribué sous licence **MIT**. Voir [LICENSE](../../LICENSE).

## À propos de l'usage de l'IA

Le projet a été développé avec de la méta-programmation assistée par IA (Llama 3.1, DeepSeek R1 et Qwen 3.5). Chaque suggestion de code, de refactorisation ou de traduction a été relue par une personne avant d'être appliquée.

## À propos des traductions

Le PT-BR et l'EN sont les langues de référence ; les autres utilisent la traduction automatique et peuvent contenir des imprécisions. Les corrections sont bienvenues.

---

<div align="center">

Fait avec ♥ par <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Mettez une étoile si Codis vous a été utile !</a>

</div>
