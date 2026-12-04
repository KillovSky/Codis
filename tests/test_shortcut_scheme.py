"""Coerência do esquema de atalhos: cada combinação aparece em uma única ação
e todo rótulo exibido na interface corresponde a um binding real."""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"

_KEYSYM = {
    "comma": ",", "period": ".", "slash": "/", "backslash": "\\",
    "grave": "`", "equal": "=", "minus": "-", "plus": "+", "space": "Space",
}
_MODS = {"Control": "Ctrl", "Alt": "Alt", "Shift": "Shift"}
_ORDER = ("Ctrl", "Alt", "Shift")


def _normalize(seq: str) -> str:
    """Converte '<Control-Shift-Key-T>' em 'Ctrl+Shift+T'."""
    parts = seq.strip("<>").split("-")
    mods = {_MODS[p] for p in parts[:-1] if p in _MODS}
    key = parts[-1] if parts[-1] else "-"
    if key in _KEYSYM:
        key = _KEYSYM[key]
    if len(key) == 1 and key.isalpha():
        if key.isupper():
            mods.add("Shift")
        key = key.upper()
    ordered = [m for m in _ORDER if m in mods]
    return "+".join([*ordered, key])


def _root_bindings() -> dict[str, list[str]]:
    text = (SRC / "_app_build.py").read_text(encoding="utf-8")
    start = text.index("def _bind_shortcuts")
    body = text[start:]
    out: dict[str, list[str]] = {}
    for m in re.finditer(r'\bb\("(<[^"]+>)"', body):
        out.setdefault(_normalize(m.group(1)), []).append(m.group(1))
    return out


def _pane_bindings() -> set[str]:
    text = (SRC / "editor" / "pane.py").read_text(encoding="utf-8")
    return {
        _normalize(m.group(1))
        for m in re.finditer(r'txt\.bind\("(<[^"]+>)"', text)
    }


def _remapper_defaults() -> set[str]:
    text = (SRC / "ui" / "key_remapper.py").read_text(encoding="utf-8")
    return {
        _normalize(m.group(1))
        for m in re.finditer(r'"default": "(<[^"]+>)"', text)
    }


def _displayed_labels() -> set[str]:
    """Rótulos com Ctrl+Shift+ ou Ctrl+Alt+ mostrados em menus e Activity Bar."""
    pattern = re.compile(r'"(Ctrl\+(?:Shift|Alt)\+[A-Za-z0-9`,\\.]+)"')
    labels: set[str] = set()
    for rel in ("_app_build.py", "ui/activity_bar.py"):
        text = (SRC / rel).read_text(encoding="utf-8")
        labels.update(pattern.findall(text))
    return labels


def test_root_sequences_are_unique() -> None:
    dup = {k: v for k, v in _root_bindings().items() if len(v) > 1}
    assert not dup, f"combinações vinculadas mais de uma vez: {dup}"


def test_displayed_labels_have_a_binding() -> None:
    bound = set(_root_bindings()) | _pane_bindings() | _remapper_defaults()
    missing = sorted(_displayed_labels() - bound)
    assert not missing, f"rótulos sem binding real: {missing}"


def test_modifier_combos_do_not_collide_between_root_and_editor() -> None:
    root = {k for k in _root_bindings() if k.startswith(("Ctrl+Shift+", "Ctrl+Alt+"))}
    shared = sorted(root & _pane_bindings())
    # Apagar linha e refazer têm a mesma ação nos dois escopos.
    assert set(shared) <= {"Ctrl+Shift+K", "Ctrl+Shift+Z"}, shared
