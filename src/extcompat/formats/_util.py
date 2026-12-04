"""Utilidades dos leitores de editores menores: cores ANSI, tabelas de função e leitura de texto."""

from __future__ import annotations

_ANSI16 = [
    "#000000", "#cd0000", "#00cd00", "#cdcd00", "#0000ee", "#cd00cd", "#00cdcd", "#e5e5e5",
    "#7f7f7f", "#ff0000", "#00ff00", "#ffff00", "#5c5cff", "#ff00ff", "#00ffff", "#ffffff",
]
_ANSI_NAMES = {
    "black": 0, "red": 1, "green": 2, "yellow": 3, "blue": 4, "magenta": 5, "cyan": 6, "white": 7,
    "brightblack": 8, "brightred": 9, "brightgreen": 10, "brightyellow": 11, "brightblue": 12,
    "brightmagenta": 13, "brightcyan": 14, "brightwhite": 15, "grey": 8, "gray": 8, "lightgrey": 7,
}


def ansi_color(token: str) -> str | None:
    """Nome ANSI (``brightblue``) ou índice 0-255 em ``#rrggbb``; ``None`` se não for nenhum."""
    token = token.strip().lower()
    if token in _ANSI_NAMES:
        return _ANSI16[_ANSI_NAMES[token]]
    if token.isdigit() and int(token) < 256:
        n = int(token)
        if n < 16:
            return _ANSI16[n]
        if n >= 232:
            level = 8 + (n - 232) * 10
            return f"#{level:02x}{level:02x}{level:02x}"
        n -= 16
        steps = (0, 95, 135, 175, 215, 255)
        return f"#{steps[n // 36]:02x}{steps[(n // 6) % 6]:02x}{steps[n % 6]:02x}"
    return None
