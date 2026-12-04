"""Base16/Base24 (tinted-theming): esquemas de 16 cores em YAML, JSON ou TOML, e os terminais que os usam."""

from __future__ import annotations

import re
from pathlib import Path

from .. import registry
from ..common import decode, title_of
from ..model import Extension, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_PAIR = re.compile(r"""\bbase0([0-9A-Fa-f])["']?\s*[:=]\s*["']?(?:#|0x)?([0-9A-Fa-f]{6})\b""")
_NAME = re.compile(r"""^\s*["']?(?:scheme|name)["']?\s*[:=]\s*["']?([^"'\n#]+)""", re.MULTILINE)
_SUFFIXES = (".yaml", ".yml", ".json", ".toml", ".conf")
_MAX_FILES = 400


def parse(text: str) -> dict[int, str]:
    found = {int(m.group(1), 16): f"#{m.group(2)}" for m in _PAIR.finditer(text)}
    return found if len(found) == 16 else {}


def _files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(*_SUFFIXES)[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and len(raw) < 60_000 and b"base0" in raw and parse(decode(raw)):
            out.append(rel)
    return out


def _is_base16(root: Path) -> bool:
    return bool(_files(Bundle(root)))


def from_base16(palette: dict[int, str], *, theme_id: str, name: str) -> ThemeSpec:
    b = palette
    fields = {
        "bg": b[0x0], "editor_bg": b[0x0], "sidebar_bg": b[0x1], "line_hl": b[0x1], "sel_bg": b[0x2],
        "t_comment": b[0x3], "gutter_fg": b[0x3], "fg_muted": b[0x4], "fg": b[0x5], "cursor": b[0x5],
        "t_variable": b[0x8], "t_tag": b[0x8], "err_fg": b[0x8], "t_number": b[0x9], "t_constant": b[0x9],
        "t_attr": b[0x9], "warn_fg": b[0xA], "t_type": b[0xA], "t_class": b[0xA], "t_string": b[0xB],
        "ok_fg": b[0xB], "t_regex": b[0xC], "t_escape": b[0xC], "t_builtin": b[0xC], "t_func": b[0xD],
        "accent": b[0xD], "t_keyword": b[0xE], "t_decorator": b[0xF], "t_operator": b[0x5],
    }
    return assemble(theme_id, name, fields)


def load_base16(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"base16.{slug(root.name)}", name=root.name, version="0", kind="base16", path=root)
    for rel in _files(bundle):
        text = decode(bundle.read(rel) or b"")
        stem = Path(rel).stem
        m = _NAME.search(text)
        ext.themes.append(from_base16(parse(text), theme_id=f"base16_{slug(stem)}", name=(m.group(1).strip() if m else title_of(stem))))
    return ext


registry.register(Format(
    "base16", "Base16 / Tinted Theming", _is_base16, load_base16, priority=65, suffixes=(".yaml", ".yml"),
    provides="esquemas de 16 cores",
))
