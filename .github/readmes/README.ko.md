<div align="center">

<img src="https://raw.githubusercontent.com/KillovSky/Codis/main/.github/Banner.png" alt="Codis" width="100%">

<h1>Codis · Caelus</h1>

<p><strong>현대적인 코드 에디터, 100% Python + Tkinter - Electron도 Node도 필요 없고, 자유롭게 커스터마이즈할 수 있습니다.</strong></p>

<p>
  <a href="https://github.com/KillovSky/Codis/releases"><img src="https://img.shields.io/github/v/release/KillovSky/Codis?style=for-the-badge&color=6c63ff&labelColor=0d0d1a&label=version" alt="version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white&labelColor=0d0d1a" alt="Python 3.12+"></a>
  <a href="../../LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge&labelColor=0d0d1a" alt="MIT"></a>
  <a href="https://github.com/KillovSky/Codis/actions/workflows/pipeline.yml"><img src="https://img.shields.io/github/actions/workflow/status/KillovSky/Codis/pipeline.yml?branch=main&style=for-the-badge&logo=github-actions&logoColor=white&labelColor=0d0d1a&label=CI" alt="CI"></a>
  <a href="https://github.com/KillovSky/Codis/discussions"><img src="https://img.shields.io/github/discussions/KillovSky/Codis?style=for-the-badge&color=8b5cf6&labelColor=0d0d1a&label=discussions" alt="discussions"></a>
</p>

<p>
  <a href="https://killovsky.github.io/Codis/"><strong>공식 사이트</strong></a> ·
  <a href="../../wiki/primeiros-passos.md"><strong>시작하기</strong></a> ·
  <a href="../../wiki/Home.md"><strong>전체 위키</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/issues/new?template=bug_report.yml"><strong>버그 신고</strong></a> ·
  <a href="https://github.com/KillovSky/Codis/discussions"><strong>토론</strong></a>
</p>

[Português](../../README.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Türkçe](README.tr.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어**

</div>

---

> 위키와 저장소 내 문서는 포르투갈어로 작성되어 있습니다.

## 빠른 시작

```bash
git clone https://github.com/KillovSky/Codis.git
cd Codis
pip install -r requirements.txt   # optional
python run.py
```

**요구 사항:** Tkinter가 포함된 Python 3.12+ (Ubuntu/Debian에서는 `sudo apt install python3-tk`). Windows에서는 `pythonw run.py`로 콘솔 창 없이 실행할 수 있습니다.

실행에 문제가 있나요? `python doctor.py`가 환경을 진단합니다.

## Codis란?

**Codis**는 Python과 Tkinter로 처음부터 작성한 완성형 데스크톱 코드 에디터입니다. Electron이나 Node.js 없이도 현대적이고 부드러운 개발 도구를 만들 수 있음을 보여 줍니다.

### 주요 기능

- **에디터:** 25개 언어 구문 강조(48개 인식), 자동 완성, 스니펫, 멀티 커서, 미니맵, Vim 모드
- **인터페이스:** 테마 21종, 도킹 가능한 패널, 선택형 시각 모드 K-UI
- **분석:** 네이티브 린터와 LSP 연동(정의, 참조, 이름 바꾸기, 호버)
- **Git:** 스테이지, 커밋, 브랜치, 시각적 diff, 인라인 blame, 대화형 리베이스
- **AI:** Anthropic, OpenAI, Gemini, Ollama, 로컬 GGUF 모델(도구 실행은 승인 방식)
- **SQL Studio와 작업:** SQLite, PostgreSQL, MySQL, DuckDB, 칸반, 스케줄러
- **라이브 채팅:** IRC, XMPP, Matrix, Slack, Discord, Telegram 등
- **터미널:** 다중 세션, 감지된 셸, 내장 Python
- **플러그인:** 샌드박스 API, 스토어, 다른 에디터 확장 가져오기
- **도구:** REST 클라이언트, 정규식 플레이그라운드, 색상 선택기, 포모도로 등(독립 실행 프로그램으로도 사용 가능)


→ [자세한 내용은 위키 참고](../../wiki/Home.md)

## 독립 실행 모드

모든 패널은 전체 에디터를 불러오지 않고 단독으로 열 수 있습니다:

```bash
python run.py sql               # SQL Studio
python run.py tasks             # Kanban
python run.py terminal .        # Terminal
python run.py git .             # Git
python run.py diff A.py B.py    # Diff
python run.py --help
```

→ [41개 모드 전체 보기](../../wiki/recursos-exclusivos.md#modos-standalone)

## 필수 단축키

| | |
|---|---|
| 명령 팔레트 | `Ctrl+Shift+P` |
| 빠른 열기 | `Ctrl+P` |
| 파일에서 검색 | `Ctrl+Shift+F` |
| 터미널 | `` Ctrl+` `` |
| 라이브 채팅 | `Ctrl+Alt+L` |
| Zen 모드 | `Ctrl+Alt+Z` |
| Vim 모드 | `Ctrl+Alt+V` |

→ [전체 단축키 참조](../../wiki/atalhos.md)

## 문서

문서는 [`wiki/`](../../wiki/Home.md)에 있으며 [공식 사이트](https://killovsky.github.io/Codis/)에도 게시됩니다. [시작하기](../../wiki/primeiros-passos.md), [인터페이스](../../wiki/interface.md), [FAQ](../../wiki/faq.md)부터 읽어 보세요.

프로젝트: [CHANGELOG](../../CHANGELOG.md) · [ROADMAP](../../ROADMAP.md) · [CONTRIBUTING](../../CONTRIBUTING.md) · [SECURITY](../../SECURITY.md)

## 기여하기

특히 **번역**, **테마**, **테스트**, **플러그인** 기여를 환영합니다. [기여 가이드](../../CONTRIBUTING.md)와 [Issues](https://github.com/KillovSky/Codis/issues)를 참고하세요.

## 라이선스

**MIT** 라이선스로 배포됩니다. [LICENSE](../../LICENSE)를 참고하세요.

## AI 사용에 대하여

이 프로젝트는 AI 보조 메타 프로그래밍(Llama 3.1, DeepSeek R1, Qwen 3.5)으로 개발되었습니다. AI가 제안한 모든 코드, 리팩터링, 번역은 적용 전에 사람이 검토했습니다.

## 번역에 대하여

PT-BR과 EN이 기준 언어이며, 나머지는 기계 번역이라 부정확한 부분이 있을 수 있습니다. 수정 제안을 환영합니다.

---

<div align="center">

♥을 담아 제작: <a href="https://github.com/KillovSky">Lucas R. ~ KillovSky</a>

<a href="https://github.com/KillovSky/Codis">Codis가 도움이 되었다면 스타를 눌러 주세요!</a>

</div>
