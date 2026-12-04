"""Helix: temas em TOML (``themes/*.toml``), com paleta."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from .. import registry
from ..common import decode, title_of
from ..model import Extension, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 200
_MARKERS = ("ui.background", "ui.text", "ui.selection", "ui.cursor", "ui.linenr")
_SYNTAX = {
    "t_keyword": ("keyword", "keyword.control"), "t_string": ("string",), "t_comment": ("comment",),
    "t_number": ("constant.numeric", "number"), "t_func": ("function", "function.method"), "t_type": ("type",),
    "t_class": ("type", "constructor"), "t_constant": ("constant", "constant.builtin"), "t_variable": ("variable",),
    "t_builtin": ("function.builtin", "keyword.builtin"), "t_operator": ("operator", "keyword.operator"),
    "t_decorator": ("attribute", "special"), "t_tag": ("tag",), "t_attr": ("attribute",),
    "t_escape": ("constant.character.escape",), "t_link": ("markup.link.url",), "t_heading": ("markup.heading",),
}


def _load(text: str) -> dict[str, Any] | None:
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return None
    return data if any(k in data for k in _MARKERS) else None


def _files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".toml")[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and b"ui." in raw and _load(decode(raw)) is not None:
            out.append(rel)
    return out


def _is_helix(root: Path) -> bool:
    return bool(_files(Bundle(root)))


def from_helix(data: dict[str, Any], *, theme_id: str, name: str) -> ThemeSpec | None:
    palette = {k: v for k, v in (data.get("palette") or {}).items() if isinstance(v, str)}

    def get(key: str, attr: str) -> str | None:
        value = data.get(key)
        if isinstance(value, str):
            value = {"fg": value}
        if not isinstance(value, dict):
            return None
        raw = value.get(attr)
        return palette.get(raw, raw) if isinstance(raw, str) else None

    fields: dict[str, str | None] = {
        "bg": get("ui.background", "bg"), "editor_bg": get("ui.background", "bg"), "fg": get("ui.text", "fg"),
        "sel_bg": get("ui.selection", "bg") or get("ui.selection.primary", "bg"),
        "cursor": get("ui.cursor", "bg") or get("ui.cursor.primary", "bg") or get("ui.cursor", "fg"),
        "line_hl": get("ui.cursorline.primary", "bg") or get("ui.cursorline", "bg"),
        "gutter_fg": get("ui.linenr", "fg"), "gutter_active_fg": get("ui.linenr.selected", "fg"),
        "statusbar_bg": get("ui.statusline", "bg"), "statusbar_fg": get("ui.statusline", "fg"),
        "err_fg": get("diagnostic.error", "fg") or get("error", "fg"), "warn_fg": get("warning", "fg"),
    }
    for target, keys in _SYNTAX.items():
        fields[target] = next((c for c in (get(k, "fg") for k in keys) if c), None)
    if not (fields["bg"] and fields["fg"]):
        return None
    return assemble(theme_id, name, fields)


def load_helix(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"helix.{slug(root.name)}", name=root.name, version="0", kind="helix", path=root)
    for rel in _files(bundle):
        stem = Path(rel).stem
        data = _load(decode(bundle.read(rel) or b"")) or {}
        spec = from_helix(data, theme_id=f"helix_{slug(stem)}", name=title_of(stem))
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append(f"{Path(rel).name}: tema herda de outro ou não define fundo e texto")
    return ext


registry.register(Format("helix", "Helix", _is_helix, load_helix, priority=64, suffixes=(".toml",), provides="temas"))
