"""IDEs feitas em Python: temas de realce do IDLE (``config-highlight.cfg``) e do Thonny (plugins).

O código do plugin do Thonny não é executado: o tema é lido da árvore sintática (``ast``), de
dicionários escritos por extenso.
"""

from __future__ import annotations

import ast
import configparser
from pathlib import Path
from typing import Any

from .. import registry
from ..common import decode
from ..model import Extension, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 200
_IDLE_TOKENS = {
    "t_keyword": "keyword", "t_string": "string", "t_comment": "comment", "t_builtin": "builtin",
    "t_func": "definition", "t_constant": "hit",
}
_THONNY_TOKENS = {
    "t_keyword": "keyword", "t_string": "string", "t_comment": "comment", "t_number": "number",
    "t_builtin": "builtin", "t_func": "definition", "t_regex": "string3", "t_class": "definition",
}


def _idle_files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".cfg", ".def")[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and b"normal-foreground" in raw and b"keyword-foreground" in raw:
            out.append(rel)
    return out


def _thonny_files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".py")[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and b"add_syntax_theme" in raw:
            out.append(rel)
    return out


def from_idle(text: str, *, prefix: str) -> list[ThemeSpec]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
    except configparser.Error:
        return []
    specs: list[ThemeSpec] = []
    for section in parser.sections():
        get = lambda key, _s=section: parser.get(_s, key, fallback="").strip() or None  # noqa: E731
        if not get("normal-foreground"):
            continue
        fields: dict[str, str | None] = {
            "fg": get("normal-foreground"), "bg": get("normal-background"), "editor_bg": get("normal-background"),
            "cursor": get("cursor-foreground"), "sel_bg": get("hilite-background"), "sel_fg": get("hilite-foreground"),
        }
        for target, token in _IDLE_TOKENS.items():
            fields[target] = get(f"{token}-foreground")
        specs.append(assemble(f"{prefix}_{slug(section)}", section, fields))
    return specs


def _literal(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return None


def from_thonny(source: str, *, prefix: str) -> list[ThemeSpec]:
    """Temas de ``add_syntax_theme(nome, pai, configurações)`` com dicionários literais."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

    def settings_of(node: ast.AST) -> dict[str, Any] | None:
        value = _literal(node)
        if isinstance(value, dict):
            return value
        if isinstance(node, ast.Name) and node.id in functions:
            for stmt in ast.walk(functions[node.id]):
                if isinstance(stmt, ast.Return) and stmt.value is not None:
                    value = _literal(stmt.value)
                    if isinstance(value, dict):
                        return value
        if isinstance(node, ast.Lambda):
            value = _literal(node.body)
            return value if isinstance(value, dict) else None
        return None

    specs: list[ThemeSpec] = []
    for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
        func = call.func
        if not (isinstance(func, ast.Attribute) and func.attr == "add_syntax_theme") or len(call.args) < 3:
            continue
        name, settings = _literal(call.args[0]), settings_of(call.args[2])
        if not isinstance(name, str) or settings is None:
            continue
        text = settings.get("TEXT") if isinstance(settings.get("TEXT"), dict) else {}
        fields: dict[str, str | None] = {"fg": text.get("foreground"), "bg": text.get("background"), "editor_bg": text.get("background"), "cursor": text.get("insertbackground")}
        for key, target in (("current_line", "line_hl"), ("SELECTION", "sel_bg")):
            entry = settings.get(key)
            if isinstance(entry, dict):
                fields[target] = entry.get("background")
        gutter = settings.get("GUTTER")
        if isinstance(gutter, dict):
            fields["gutter_fg"] = gutter.get("foreground")
        for target, token in _THONNY_TOKENS.items():
            entry = settings.get(token)
            if isinstance(entry, dict) and isinstance(entry.get("foreground"), str):
                fields[target] = entry["foreground"]
        if fields["bg"] or fields["fg"]:
            specs.append(assemble(f"{prefix}_{slug(name)}", name, {k: v for k, v in fields.items() if isinstance(v, str)}))
    return specs


def _is_idle(root: Path) -> bool:
    return bool(_idle_files(Bundle(root)))


def _is_thonny(root: Path) -> bool:
    return bool(_thonny_files(Bundle(root)))


def load_idle(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"idle.{slug(root.name)}", name=root.name, version="0", kind="idle", path=root)
    for rel in _idle_files(bundle):
        ext.themes.extend(from_idle(decode(bundle.read(rel) or b""), prefix=f"idle_{slug(root.name)}"))
    if not ext.themes:
        ext.warnings.append("nenhum tema de realce encontrado")
    return ext


def load_thonny(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"thonny.{slug(root.name)}", name=root.name, version="0", kind="thonny", path=root)
    for rel in _thonny_files(bundle):
        ext.themes.extend(from_thonny(decode(bundle.read(rel) or b""), prefix=f"thonny_{slug(root.name)}"))
    if not ext.themes:
        ext.warnings.append("temas montados por código (não por dicionários literais) não são lidos")
    ext.ignored.append("o restante do código Python do plugin (não é executado)")
    return ext


registry.register(Format(
    "idle", "IDLE", _is_idle, load_idle, priority=50, suffixes=(".cfg",),
    provides="temas de realce de sintaxe",
))
registry.register(Format(
    "thonny", "Thonny", _is_thonny, load_thonny, priority=51, suffixes=(".py",),
    provides="temas de sintaxe de plugins",
))
