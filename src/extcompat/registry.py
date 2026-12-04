"""Registro dos formatos de extensão conhecidos.

Cada formato (VS Code, Sublime, JetBrains...) se registra com uma função que reconhece a pasta
e outra que a lê e devolve um ``Extension``. Adicionar um formato novo não exige mexer no
instalador nem no diálogo: basta registrar.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .model import Extension


@dataclass(frozen=True)
class Format:
    kind: str
    label: str
    detect: Callable[[Path], bool]
    load: Callable[[Path, set[str]], Extension]
    # Quanto menor, mais cedo o formato é testado (o ``package.json`` do VS Code, do Atom e do
    # Brackets é o mesmo nome de arquivo, então os mais específicos precisam vir antes).
    priority: int = 50
    # Sufixos de arquivo avulso que o instalador aceita (``.vim``, ``.tmtheme``...).
    suffixes: tuple[str, ...] = ()
    # Do que se trata, para o texto do diálogo.
    provides: str = ""


_FORMATS: dict[str, Format] = {}


def register(fmt: Format) -> Format:
    _FORMATS[fmt.kind] = fmt
    return fmt


def formats() -> list[Format]:
    return sorted(_FORMATS.values(), key=lambda f: (f.priority, f.kind))


def get(kind: str) -> Format | None:
    return _FORMATS.get(kind)


def label(kind: str) -> str:
    fmt = _FORMATS.get(kind)
    return fmt.label if fmt else kind


def detect(path: Path) -> Format | None:
    """Formato da pasta (ou do arquivo avulso, quando o sufixo basta para saber)."""
    if path.is_file():
        name = path.name.lower()
        return next((f for f in formats() if any(name.endswith(s) for s in f.suffixes)), None)
    for fmt in formats():
        try:
            if fmt.detect(path):
                return fmt
        except OSError:
            continue
    return None


def file_suffixes() -> list[str]:
    """Todos os sufixos de arquivo avulso aceitos, sem repetição e em ordem estável."""
    seen: dict[str, None] = {}
    for fmt in formats():
        for suffix in fmt.suffixes:
            seen.setdefault(suffix)
    return list(seen)
