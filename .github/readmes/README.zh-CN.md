<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>现代化代码编辑器，100% Python + Tkinter - 无需 Electron 和 Node，可高度自定义。</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>官方网站</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>快速上手</strong></a> ·
  <a href="../../wiki/Home.md"><strong>完整 Wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>报告问题</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>讨论区</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Wiki 和仓库内的文档均为葡萄牙语。

## 快速开始

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**环境要求：** Python 3.12+ 且带 Tkinter（Ubuntu/Debian 上执行 `sudo apt install python3-tk`）。在 Windows 上使用 `pythonw run.py` 可无控制台窗口启动。

无法运行？`python doctor.py` 会诊断你的环境。

## Codis 是什么？

**Codis** 是一款完整的桌面代码编辑器，使用 Python 和 Tkinter 从零编写。它证明了无需 Electron 或 Node.js，也能做出现代、流畅的开发工具。

### 主要特性

- **编辑器：** 支持 25 种语言的语法高亮（可识别 48 种）、自动补全、代码片段、多光标、缩略图、Vim 模式
- **界面：** 21 个主题、可停靠面板，以及可选的视觉模式 K-UI
- **分析：** 原生 Linter 与 LSP 集成（定义、引用、重命名、悬停提示）
- **Git：** 暂存、提交、分支、可视化 diff、行内 blame 与交互式 rebase
- **AI：** Anthropic、OpenAI、Gemini、Ollama 及本地 GGUF 模型，工具调用需确认
- **SQL Studio 与任务：** SQLite、PostgreSQL、MySQL、DuckDB、看板与计划任务
- **实时聊天：** IRC、XMPP、Matrix、Slack、Discord、Telegram 等
- **终端：** 多会话、自动检测的 Shell 与内置 Python
- **插件：** 带沙箱的 API、插件商店，并可导入其他编辑器的扩展
- **工具：** REST 客户端、正则测试器、取色器、番茄钟等，也可作为独立程序运行


→ [详情见 Wiki](../../wiki/Home.md)

## 独立模式

任何面板都可以单独打开，无需加载完整编辑器：

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [全部 41 种模式](../../wiki/recursos-exclusivos.md#modos-standalone)

## 常用快捷键

| | |
|---|---|
| 命令面板 | `Ctrl+Shift+P` |
| 快速打开 | `Ctrl+P` |
| 在文件中搜索 | `Ctrl+Shift+F` |
| 终端 | `` Ctrl+` `` |
| 实时聊天 | `Ctrl+Alt+L` |
| Zen 模式 | `Ctrl+Alt+Z` |
| Vim 模式 | `Ctrl+Alt+V` |

→ [完整快捷键参考](../../wiki/atalhos.md)

## 文档

文档位于 [`wiki/`](../../wiki/Home.md)，同时发布在[官方网站](https://killovsky.github.io/Codis/)。建议从[快速入门](../../wiki/primeiros-passos.md)、[界面](../../wiki/interface.md)和[常见问题](../../wiki/faq.md)开始。

项目: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## 参与贡献

欢迎贡献，尤其是**翻译**、**主题**、**测试**和**插件**。请查看[贡献指南](../../CONTRIBUTING.md)和 [Issues](https://github.com/KillovSky/Codis/issues)。

## 许可证

基于 **MIT** 许可证发布。详见 [LICENSE](../../LICENSE)。

## 关于 AI 的使用

本项目借助 AI 辅助的元编程开发（Llama 3.1、DeepSeek R1 和 Qwen 3.5）。所有由 AI 建议的代码、重构和翻译在应用前都经过人工审阅。

## 关于翻译

PT-BR 和 EN 为基准语言，其余语言使用机器翻译，可能存在不准确之处，欢迎指正。

---

<div align="center">

用 ♥ 制作，作者 <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">如果 Codis 对你有帮助，请点个 Star！</a>

</div>
