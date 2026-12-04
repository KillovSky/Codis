"""Operações puras sobre cores ``#rrggbb`` (sem dependência do Tk).

Reúne o que antes existia em cópias nos painéis: conversão hex/RGB, mistura e
clareamento. ``src.theme.utils`` reexporta :func:`hex_to_rgb` por compatibilidade.
"""

from __future__ import annotations


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Converte ``#rgb`` ou ``#rrggbb`` (``#`` opcional) em ``(r, g, b)`` de 0 a 255.

    Raises:
        ValueError: se o texto não for uma cor hexadecimal válida.
    """
    digits = color.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    if len(digits) != 6:
        raise ValueError(f"Cor hexadecimal inválida: {color!r}")
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    """Converte ``(r, g, b)`` em ``#rrggbb`` minúsculo."""
    return f"#{r:02x}{g:02x}{b:02x}"


def mix(start: str, end: str, amount: float) -> str:
    """Mistura ``start`` com ``end``: ``0`` devolve ``start`` e ``1`` devolve ``end``.

    Entradas inválidas devolvem ``start`` sem levantar, para que um tema com uma
    cor malformada não derrube a interface.
    """
    try:
        a, b = hex_to_rgb(start), hex_to_rgb(end)
    except ValueError:
        return start
    amount = max(0.0, min(1.0, amount))
    return rgb_to_hex(*(round(x + (y - x) * amount) for x, y in zip(a, b, strict=True)))


def lighten(color: str, amount: int = 20) -> str:
    """Soma ``amount`` a cada canal (limitado a 255); cor inválida volta inalterada."""
    try:
        r, g, b = hex_to_rgb(color)
    except ValueError:
        return color
    return rgb_to_hex(min(255, r + amount), min(255, g + amount), min(255, b + amount))
