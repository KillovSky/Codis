"""Pulsar e Atom: temas de sintaxe e de interface (LESS), gramáticas, snippets e comentários (CSON/JSON)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import cson, lessish, registry
from ..common import decode, scope_lang
from ..jsonc import as_dict
from ..model import Extension, SnippetSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import from_scope_rules, slug
from . import _tm

_MAX_FILES = 300
_SYNTAX_VARS = {
    "fg": "syntax-text-color", "bg": "syntax-background-color", "editor_bg": "syntax-background-color",
    "cursor": "syntax-cursor-color", "sel_bg": "syntax-selection-color", "line_hl": "syntax-cursor-line",
    "gutter_fg": "syntax-gutter-text-color", "gutter_active_fg": "syntax-gutter-text-color-selected",
}
_UI_VARS = {
    "sidebar_bg": "tool-panel-background-color", "tabbar_bg": "tab-bar-background-color",
    "tab_act_bg": "tab-background-color-active", "border": "base-border-color",
    "input_bg": "input-background-color", "btn_bg": "button-background-color",
    "panel_bg": "base-background-color", "floating_bg": "overlay-background-color",
    "accent": "background-color-info",
}


def _package_json(bundle: Bundle) -> dict[str, Any]:
    raw = bundle.read("package.json")
    try:
        return as_dict(json.loads(decode(raw))) if raw else {}
    except ValueError:
        return {}


def _is_pulsar(root: Path) -> bool:
    bundle = Bundle(root)
    pkg = _package_json(bundle)
    engines = as_dict(pkg.get("engines"))
    if "atom" in engines or "pulsar" in engines:
        return True
    return bool(pkg) and (
        bool(bundle.glob("grammars/*.cson", "snippets/*.cson", "styles/syntax-variables.less"))
        or pkg.get("theme") in ("syntax", "ui")
    )


def _class_scope(selector: str) -> str | None:
    """Escopo TextMate para o último seletor composto: ``.syntax--keyword.syntax--control`` -> ``keyword.control``."""
    last = selector.strip().split()[-1] if selector.strip() else ""
    last = last.split(":")[0]
    classes = [c.removeprefix("syntax--") for c in re.findall(r"\.([\w-]+)", last)]
    classes = [c for c in classes if c not in ("source", "text", "editor", "shell-session")]
    return ".".join(classes) if classes else None


def theme_from_less(files: dict[str, str], *, theme_id: str, name: str):
    """Tema a partir dos arquivos LESS do pacote (variáveis ``@syntax-*`` e regras ``.syntax--*``)."""
    table: dict[str, str] = {}
    for text in files.values():
        table.update(lessish.variables(text))
    fields: dict[str, str | None] = {}
    for target, var in {**_UI_VARS, **_SYNTAX_VARS}.items():
        if var in table:
            fields[target] = table[var]
    rules: list[tuple[list[str], str]] = []
    for text in files.values():
        for selector, decl in lessish.parse_rules(text, table):
            color = decl.get("color")
            for sel in selector.split(","):
                scope = _class_scope(sel)
                if scope and color and lessish.col.parse(color) is not None and "syntax--" in sel + "." + scope:
                    rules.append(([scope], color))
    if not (fields.get("bg") or fields.get("fg")):
        return None
    return from_scope_rules(theme_id, name, fields=fields, rules=rules)


def _snippet_specs(data: Any) -> list[SnippetSpec]:
    out: list[SnippetSpec] = []
    for selector, entries in as_dict(data).items():
        lang = scope_lang(str(selector))
        if not lang:
            continue
        for title, entry in as_dict(entries).items():
            entry = as_dict(entry)
            prefix, body = entry.get("prefix"), entry.get("body")
            if isinstance(prefix, str) and isinstance(body, str) and prefix and body:
                out.append(SnippetSpec(lang, prefix, body, str(title)))
    return out


def _read_data(bundle: Bundle, rel: str) -> Any:
    raw = bundle.read(rel)
    if raw is None:
        raise ValueError("arquivo grande demais ou ilegível")
    text = decode(raw)
    return json.loads(text) if rel.lower().endswith(".json") else cson.loads(text)


def load_pulsar(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    pkg = _package_json(bundle)
    name = str(pkg.get("name") or root.name)
    ext = Extension(
        id=f"pulsar.{slug(name)}", name=name, version=str(pkg.get("version") or "0"), kind="pulsar", path=root,
        publisher=str(as_dict(pkg.get("author")).get("name") or pkg.get("author") or "") if pkg.get("author") else "",
        description=str(pkg.get("description") or ""),
    )

    less = {rel: bundle.text(rel) or "" for rel in bundle.with_suffix(".less", ".css")[:_MAX_FILES] if rel.startswith(("styles/", "index"))}
    if pkg.get("theme") in ("syntax", "ui") or any("syntax-variables" in r for r in less):
        spec = theme_from_less(less, theme_id=f"pulsar_{slug(name)}", name=name)
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append("tema sem cores literais; paletas montadas por funções do LESS não são avaliadas")

    comments: dict[str, tuple[str | None, tuple[str, str] | None]] = {}
    for rel in bundle.glob("settings/*.cson", "settings/*.json")[:_MAX_FILES]:
        try:
            data = _read_data(bundle, rel)
        except (ValueError, RecursionError):
            continue
        for selector, conf in as_dict(data).items():
            editor = as_dict(as_dict(conf).get("editor"))
            start = editor.get("commentStart")
            if isinstance(start, str) and start.strip():
                end = editor.get("commentEnd")
                block = (start.strip(), str(end).strip()) if isinstance(end, str) and end.strip() else None
                comments[str(selector).lstrip(".")] = (None if block else start.strip(), block)

    for rel in bundle.glob("grammars/*.cson", "grammars/*.json")[:_MAX_FILES]:
        try:
            grammar = _read_data(bundle, rel)
            if not isinstance(grammar, dict):
                raise ValueError("gramática não é um objeto")
            _tm.language_from_grammar(grammar, ext, known, fallback=Path(rel).stem, comments=comments)
        except (ValueError, RecursionError) as exc:
            ext.warnings.append(f"gramática ilegível: {Path(rel).name} ({exc})")

    for rel in bundle.glob("snippets/*.cson", "snippets/*.json")[:_MAX_FILES]:
        try:
            ext.snippets.extend(_snippet_specs(_read_data(bundle, rel)))
        except (ValueError, RecursionError):
            ext.warnings.append(f"snippets ilegíveis: {Path(rel).name}")

    if pkg.get("main") or bundle.has("lib/main.js") or bundle.has("lib/main.coffee"):
        ext.ignored.append("código JavaScript/CoffeeScript do pacote (usa a API do Atom, não é executado)")
    if bundle.glob("keymaps/*", "menus/*"):
        ext.ignored.append("atalhos e menus")
    return ext


registry.register(Format(
    "pulsar", "Pulsar / Atom", _is_pulsar, load_pulsar, priority=10,
    suffixes=(),
    provides="temas, gramáticas, snippets e comentários",
))
