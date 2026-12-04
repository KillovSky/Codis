<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>Modern kod düzenleyici, %100 Python + Tkinter - Electron yok, Node yok, tamamen özelleştirilebilir.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>Web sitesi</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>Başlayın</strong></a> ·
  <a href="../../wiki/Home.md"><strong>Tam wiki</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>Hata bildir</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>Tartışmalar</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · **Türkçe** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md)

</div>

---

> Wiki ve depodaki belgeler Portekizce yazılmıştır.

## Hızlı Başlangıç

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**Gereksinimler:** Tkinter'lı Python 3.12+ (Ubuntu/Debian'da `sudo apt install python3-tk`). Windows'ta `pythonw run.py` konsol penceresi olmadan başlatır.

Çalıştırmakta sorun mu var? `python doctor.py` ortamınızı denetler.

## Codis nedir?

**Codis**, Python ve Tkinter ile sıfırdan yazılmış eksiksiz bir masaüstü kod düzenleyicidir. Modern ve akıcı bir geliştirme aracının Electron veya Node.js olmadan da yapılabileceğini gösterir.

### Öne çıkanlar

- **Düzenleyici:** sözdizimi renklendirmeli 25 dil (48 tanınan), otomatik tamamlama, snippet'ler, çoklu imleç, minimap, Vim modu
- **Arayüz:** 21 tema, yerleştirilebilir paneller ve isteğe bağlı görsel mod K-UI
- **Analiz:** yerel linter'lar ve LSP desteği (tanım, başvurular, yeniden adlandırma, hover)
- **Git:** stage, commit, dallar, görsel diff, satır içi blame ve etkileşimli rebase
- **Yapay zekâ:** Anthropic, OpenAI, Gemini, Ollama ve yerel GGUF modelleri, araç onayıyla
- **SQL Studio ve Görevler:** SQLite, PostgreSQL, MySQL, DuckDB, Kanban ve zamanlayıcı
- **Canlı sohbet:** IRC, XMPP, Matrix, Slack, Discord, Telegram ve daha fazlası
- **Terminal:** birden çok oturum, algılanan kabuklar ve dahili Python
- **Eklentiler:** sandbox'lı API, mağaza ve diğer düzenleyicilerin uzantılarını içe aktarma
- **Araçlar:** REST Client, Regex Playground, renk seçici, Pomodoro ve daha fazlası, bağımsız programlar olarak da


→ [Ayrıntılar wiki'de](../../wiki/Home.md)

## Bağımsız modlar

Her panel, tüm düzenleyiciyi yüklemeden tek başına açılabilir:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [41 modun tamamı](../../wiki/recursos-exclusivos.md#modos-standalone)

## Temel kısayollar

| | |
|---|---|
| Komut Paleti | `Ctrl+Shift+P` |
| Hızlı Aç | `Ctrl+P` |
| Dosyalarda ara | `Ctrl+Shift+F` |
| Terminal | `` Ctrl+` `` |
| Canlı Sohbet | `Ctrl+Alt+L` |
| Zen Modu | `Ctrl+Alt+Z` |
| Vim Modu | `Ctrl+Alt+V` |

→ [Kısayolların tam listesi](../../wiki/atalhos.md)

## Belgeler

Belgeler [`wiki/`](../../wiki/Home.md) içinde bulunur ve [web sitesinde](https://killovsky.github.io/Codis/) da yayımlanır. [Başlarken](../../wiki/primeiros-passos.md), [Arayüz](../../wiki/interface.md) ve [SSS](../../wiki/faq.md) sayfalarıyla başlayın.

Proje: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## Katkıda bulunma

Özellikle **çeviriler**, **temalar**, **testler** ve **eklentiler** olmak üzere katkılar memnuniyetle karşılanır. [Katkı Rehberi](../../CONTRIBUTING.md) ve [Issues](https://github.com/KillovSky/Codis/issues) sayfalarına bakın.

## Lisans

**MIT** lisansı altında dağıtılır. Bkz. [LICENSE](../../LICENSE).

## Yapay zekâ kullanımı hakkında

Proje, yapay zekâ destekli meta-programlama ile geliştirildi (Llama 3.1, DeepSeek R1 ve Qwen 3.5). Önerilen her kod değişikliği, yeniden düzenleme ve çeviri uygulanmadan önce bir kişi tarafından gözden geçirildi.

## Çeviriler hakkında

PT-BR ve EN referans dillerdir; diğerleri makine çevirisi kullanır ve hatalar içerebilir. Düzeltmeler memnuniyetle karşılanır.

---

<div align="center">

♥ ile yapıldı: <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Codis işinize yaradıysa bir yıldız verin!</a>

</div>
