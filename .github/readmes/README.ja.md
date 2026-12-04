<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>モダンなコードエディタ。100% Python + Tkinter で、Electron も Node も不要、自由にカスタマイズできます。</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>公式サイト</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>はじめに</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Wiki 全体</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>バグを報告</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>ディスカッション</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md)

</div>

---

> Wiki とリポジトリ内のドキュメントはポルトガル語で書かれています。

## クイックスタート

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**必要環境:** Tkinter 付きの Python 3.12 以上（Ubuntu/Debian では `sudo apt install python3-tk`）。Windows ではコンソールなしで起動するには `pythonw run.py` を使います。

起動できない場合は、`python doctor.py` で環境を診断できます。

## Codis とは？

**Codis** は、Python と Tkinter でゼロから作られたデスクトップ向けの本格的なコードエディタです。Electron や Node.js なしでも、モダンで滑らかな開発ツールが作れることを示しています。

### 主な特長

- **エディタ:** 25 言語のシンタックスハイライト（認識は 48 言語）、補完、スニペット、マルチカーソル、ミニマップ、Vim モード
- **インターフェース:** 21 種類のテーマ、ドッキング可能なパネル、任意で使えるビジュアルモード K-UI
- **解析:** ネイティブ Linter と LSP 連携（定義、参照、リネーム、ホバー）
- **Git:** ステージ、コミット、ブランチ、ビジュアル diff、インライン blame、対話的リベース
- **AI:** Anthropic、OpenAI、Gemini、Ollama、ローカル GGUF モデル（ツール実行は承認制）
- **SQL Studio とタスク:** SQLite、PostgreSQL、MySQL、DuckDB、カンバン、スケジューラ
- **ライブチャット:** IRC、XMPP、Matrix、Slack、Discord、Telegram など
- **ターミナル:** 複数セッション、検出されたシェル、内蔵 Python
- **プラグイン:** サンドボックス付き API、ストア、他エディタの拡張機能のインポート
- **ツール:** REST クライアント、正規表現プレイグラウンド、カラーピッカー、ポモドーロなど（単体プログラムとしても利用可）


→ [詳細は Wiki へ](../../wiki/Home.md)

## スタンドアロンモード

どのパネルも、エディタ全体を読み込まずに単独で開けます:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [41 種類すべてのモード](../../wiki/recursos-exclusivos.md#modos-standalone)

## 基本のショートカット

| | |
|---|---|
| コマンドパレット | `Ctrl+Shift+P` |
| クイックオープン | `Ctrl+P` |
| ファイル内検索 | `Ctrl+Shift+F` |
| ターミナル | `` Ctrl+` `` |
| ライブチャット | `Ctrl+Alt+L` |
| Zen モード | `Ctrl+Alt+Z` |
| Vim モード | `Ctrl+Alt+V` |

→ [ショートカット一覧](../../wiki/atalhos.md)

## ドキュメント

ドキュメントは [`wiki/`](../../wiki/Home.md) にあり、[公式サイト](https://killovsky.github.io/Codis/)でも公開しています。まずは[はじめに](../../wiki/primeiros-passos.md)、[インターフェース](../../wiki/interface.md)、[FAQ](../../wiki/faq.md)をご覧ください。

プロジェクト: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## 貢献するには

**翻訳**、**テーマ**、**テスト**、**プラグイン**を中心に、貢献を歓迎します。[コントリビューションガイド](../../CONTRIBUTING.md)と [Issues](https://github.com/KillovSky/Codis/issues) をご覧ください。

## ライセンス

**MIT** ライセンスで配布されています。[LICENSE](../../LICENSE) を参照してください。

## AI の利用について

本プロジェクトは AI 支援のメタプログラミング（Llama 3.1、DeepSeek R1、Qwen 3.5）で開発されました。AI が提案したコード、リファクタリング、翻訳は、適用前にすべて人が確認しています。

## 翻訳について

PT-BR と EN が基準言語で、その他は機械翻訳のため不正確な箇所があるかもしれません。修正を歓迎します。

---

<div align="center">

♥ を込めて制作: <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Codis が役に立ったらスターをお願いします！</a>

</div>
