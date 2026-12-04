"""Fonte única da versão do Codis: ``APP_VERSION`` em ``src/constants.py``.

Lê o valor com expressão regular, sem importar o pacote (que exige Tkinter), para
poder ser usado por ``setup.py``, pelos scripts de build e pelo pipeline.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONSTANTS = ROOT / "src" / "constants.py"


def read_constant(name: str, root: Path = ROOT) -> str:
    """Valor da constante de texto ``name`` em ``src/constants.py``.

    Raises:
        RuntimeError: se a constante não existir.
    """
    text = (root / "src" / "constants.py").read_text(encoding="utf-8")
    match = re.search(rf'^{re.escape(name)}\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if match is None:
        raise RuntimeError(f"{name} não encontrado em src/constants.py")
    return match.group(1)


def app_version(root: Path = ROOT) -> str:
    """Versão atual do Codis (``APP_VERSION``)."""
    return read_constant("APP_VERSION", root)


def app_codename(root: Path = ROOT) -> str:
    """Codinome da versão atual (``APP_CODENAME``)."""
    return read_constant("APP_CODENAME", root)
