"""Utilidades de cor: hex com alfa, mistura e luminância."""

from __future__ import annotations

import colorsys
import re

_HEX = re.compile(r"^#?([0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_FUNC = re.compile(r"^(rgba?|hsla?)\(\s*([^()]+?)\s*\)$", re.IGNORECASE)
_NUM = re.compile(r"^([+-]?\d*\.?\d+)(%|deg)?$")

_NAMED = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "yellow": "#ffff00", "cyan": "#00ffff", "magenta": "#ff00ff",
    "gray": "#808080", "grey": "#808080", "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9",
    "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3", "orange": "#ffa500",
    "brown": "#a52a2a", "purple": "#800080", "darkred": "#8b0000", "darkgreen": "#006400",
    "darkblue": "#00008b", "darkcyan": "#008b8b", "darkmagenta": "#8b008b",
    "lightred": "#ff8080", "lightgreen": "#90ee90", "lightblue": "#add8e6",
    "lightcyan": "#e0ffff", "lightmagenta": "#ff80ff", "lightyellow": "#ffffe0",
}


def _parse_func(name: str, args: str) -> tuple[int, int, int, float] | None:
    """``rgb()``, ``rgba()``, ``hsl()`` e ``hsla()``, nas sintaxes antiga (vírgulas) e nova (espaços)."""
    parts = [p for p in re.split(r"[\s,/]+", args.strip()) if p]
    if len(parts) not in (3, 4):
        return None
    nums: list[tuple[float, str]] = []
    for part in parts:
        m = _NUM.match(part)
        if not m:
            return None
        nums.append((float(m.group(1)), m.group(2) or ""))
    alpha = 1.0
    if len(nums) == 4:
        alpha = nums[3][0] / 100 if nums[3][1] == "%" else nums[3][0]
        alpha = max(0.0, min(1.0, alpha))
    if name.lower().startswith("rgb"):
        rgb = [v * 2.55 if unit == "%" else v for v, unit in nums[:3]]
        return tuple(int(max(0, min(255, round(c)))) for c in rgb) + (alpha,)  # type: ignore[return-value]
    hue = (nums[0][0] % 360) / 360
    sat = max(0.0, min(1.0, nums[1][0] / 100))
    light = max(0.0, min(1.0, nums[2][0] / 100))
    r, g, b = colorsys.hls_to_rgb(hue, light, sat)
    return round(r * 255), round(g * 255), round(b * 255), alpha


def parse(value: object) -> tuple[int, int, int, float] | None:
    """Lê hex (``#rgb``, ``#rgba``, ``#rrggbb``, ``#rrggbbaa``) e ``rgb()``/``hsl()``; devolve ``(r, g, b, alfa)``."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    func = _FUNC.match(text)
    if func:
        return _parse_func(func.group(1), func.group(2))
    named = _NAMED.get(text.lower())
    if named:
        text = named
    m = _HEX.match(text)
    if not m:
        return None
    h = m.group(1)
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    alpha = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
    return r, g, b, alpha


def to_hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(v))) for v in (r, g, b)))


def normalize(value: object, over: str | None = None) -> str | None:
    """``#rrggbb`` válido ou ``None``. Com alfa, mistura sobre ``over`` (Tk não tem transparência)."""
    parsed = parse(value)
    if parsed is None:
        return None
    r, g, b, a = parsed
    if a >= 0.999:
        return to_hex(r, g, b)
    base = parse(over) if over else None
    if base is None:
        return to_hex(r, g, b)
    return to_hex(r * a + base[0] * (1 - a), g * a + base[1] * (1 - a), b * a + base[2] * (1 - a))


def mix(a: str, b: str, amount: float) -> str:
    """Mistura ``a`` com ``b``: ``amount=0`` dá ``a`` e ``1`` dá ``b``."""
    pa, pb = parse(a), parse(b)
    if pa is None or pb is None:
        return a
    return to_hex(*(pa[i] + (pb[i] - pa[i]) * amount for i in range(3)))


def luminance(value: str) -> float:
    """Luminância relativa de 0 (preto) a 1 (branco)."""
    p = parse(value)
    if p is None:
        return 0.0

    def lin(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(p[0]) + 0.7152 * lin(p[1]) + 0.0722 * lin(p[2])


def is_dark(value: str) -> bool:
    return luminance(value) < 0.18


def hsl(value: str) -> tuple[float, float, float] | None:
    """Matiz (0-1), saturação e luminosidade (0-1) de uma cor."""
    p = parse(value)
    if p is None:
        return None
    h, light, sat = colorsys.rgb_to_hls(p[0] / 255, p[1] / 255, p[2] / 255)
    return h, sat, light


def shift_lightness(value: str, amount: float) -> str:
    """Clareia (``amount`` > 0) ou escurece (< 0) em pontos da luminosidade, de -1 a 1."""
    parts = hsl(value)
    if parts is None:
        return value
    h, sat, light = parts
    light = max(0.0, min(1.0, light + amount))
    r, g, b = colorsys.hls_to_rgb(h, light, sat)
    return to_hex(r * 255, g * 255, b * 255)
