"""Formatação de texto compartilhada (tamanhos de arquivo, etc.)."""

from __future__ import annotations

_UNITS = ("B", "KB", "MB", "GB", "TB")


def format_size(size: float | None, unknown: str = "") -> str:
    """Tamanho legível: ``512 B``, ``1.5 KB``, ``3.2 MB``...

    Args:
        size: Quantidade de bytes; ``None`` significa desconhecido.
        unknown: Texto devolvido quando ``size`` é ``None``.
    """
    if size is None:
        return unknown
    value = float(size)
    for unit in _UNITS[:-1]:
        if abs(value) < 1024:
            return f"{value:.0f} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} {_UNITS[-1]}"
