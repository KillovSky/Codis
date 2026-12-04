#!/usr/bin/env python3
"""Propaga a versão de ``src/constants.py`` (``APP_VERSION``) para os arquivos que a exibem.

Para lançar uma nova versão basta mudar ``APP_VERSION`` e rodar:

    python tools/sync_version.py           # atualiza os arquivos
    python tools/sync_version.py --check   # falha se algum estiver fora de sincronia (CI)

O que é atualizado:
  - trechos entre ``<!--v-->`` e ``<!--/v-->`` em qualquer ``*.md`` (fora de docs/) e em
    ``docs/index.html``, a página inicial escrita à mão, que o ``build_site.py`` não gera;
  - ``version`` e, quando a versão muda, ``date-released`` do ``CITATION.cff``.

``pyproject.toml``, ``setup.py``, ``package_codis.py`` e o pipeline já leem a versão direto
de ``APP_VERSION`` (ver ``tools/appversion.py``) e não precisam de ajuste.
"""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

from appversion import ROOT, app_version

MARKER = re.compile(r"<!--v-->[0-9A-Za-z.+-]*<!--/v-->")
SKIP_DIRS = {"docs", ".git", "node_modules", "dist", "build"}
CITATION = ROOT / "CITATION.cff"


def stamp(text: str, version: str) -> str:
    """Troca o conteúdo de cada ``<!--v-->...<!--/v-->`` por ``version``."""
    return MARKER.sub(f"<!--v-->{version}<!--/v-->", text)


def expand_markers(text: str, version: str) -> str:
    """Troca cada marcador completo pela versão, sem deixar comentários (para o site)."""
    return MARKER.sub(version, text)


def marked_files() -> list[Path]:
    """Arquivos de texto que contêm marcadores de versão."""
    candidates = [p for p in ROOT.rglob("*.md") if not SKIP_DIRS & set(p.relative_to(ROOT).parts)]
    candidates.append(ROOT / "docs" / "index.html")
    return [p for p in candidates if p.exists() and MARKER.search(p.read_text(encoding="utf-8"))]


def citation_text(version: str, today: str) -> str:
    """Conteúdo do ``CITATION.cff`` para ``version`` (a data só muda se a versão mudar)."""
    text = CITATION.read_text(encoding="utf-8")
    current = re.search(r'^version:\s*"([^"]*)"', text, re.MULTILINE)
    if current is not None and current.group(1) == version:
        return text
    text = re.sub(r'^version:\s*"[^"]*"', f'version: "{version}"', text, flags=re.MULTILINE)
    return re.sub(r'^date-released:\s*"[^"]*"', f'date-released: "{today}"', text, flags=re.MULTILINE)


def pending(version: str, today: str) -> dict[Path, str]:
    """Arquivos cujo conteúdo mudaria, com o conteúdo novo."""
    changes: dict[Path, str] = {}
    for path in marked_files():
        old = path.read_text(encoding="utf-8")
        new = stamp(old, version)
        if new != old:
            changes[path] = new
    if CITATION.exists():
        old = CITATION.read_text(encoding="utf-8")
        new = citation_text(version, today)
        if new != old:
            changes[CITATION] = new
    return changes


def main(argv: list[str]) -> int:
    version = app_version()
    changes = pending(version, date.today().isoformat())
    if "--check" in argv:
        if changes:
            names = "\n  ".join(str(p.relative_to(ROOT)) for p in changes)
            print(f"Versão fora de sincronia com APP_VERSION={version}; rode `python tools/sync_version.py`:\n  {names}")
            return 1
        print(f"Versão {version} sincronizada.")
        return 0
    for path, content in changes.items():
        path.write_text(content, encoding="utf-8")
    print(f"Versão {version}: {len(changes)} arquivo(s) atualizado(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
