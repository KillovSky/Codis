"""Sublime Text e TextMate: esquemas de cores, sintaxes, snippets e preferências de comentário."""

from __future__ import annotations

import ast
import json
import plistlib
import re
from pathlib import Path
from typing import Any

from .. import colors as col
from .. import registry, textmate
from ..common import decode
from ..jsonc import as_dict, loads_jsonc
from ..model import CodeCommand, CodeInfo, Extension, SnippetSpec
from ..registry import Format
from ..safexml import child, parse_xml
from ..sources import Bundle
from ..themes import from_scope_rules, selector_scopes, slug
from . import _tm

_THEME_SUFFIXES = (".tmtheme", ".sublime-color-scheme")
_SYNTAX_SUFFIXES = (".sublime-syntax", ".tmlanguage", ".tmlanguage.json")
_SNIPPET_SUFFIXES = (".sublime-snippet", ".tmsnippet", ".sublime-completions")
_MARKERS = (*_THEME_SUFFIXES, *_SYNTAX_SUFFIXES, *_SNIPPET_SUFFIXES, ".tmpreferences")
_MAX_THEMES, _MAX_SYNTAXES, _MAX_SNIPPETS = 80, 60, 3000

# Arquivos do Sublime que o Codis não tem como usar.
_IGNORED_SUFFIXES = {
    ".sublime-commands": "comandos", ".sublime-keymap": "atalhos", ".sublime-menu": "menus",
    ".sublime-theme": "temas de interface do Sublime", ".sublime-build": "sistemas de build",
    ".sublime-macro": "macros", ".sublime-mousemap": "mapas de mouse",
}


def _is_sublime(root: Path) -> bool:
    return bool(Bundle(root).with_suffix(*_MARKERS))


# --- cores -------------------------------------------------------------------------------


def _split_top(text: str) -> list[str]:
    """Divide em termos separados por espaço, sem partir o que está entre parênteses."""
    tokens, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch.isspace() and depth == 0:
            if i > start:
                tokens.append(text[start:i])
            start = i + 1
    if start < len(text):
        tokens.append(text[start:])
    return tokens


def _adjust(color: str, adjuster: str) -> str:
    alpha = re.fullmatch(r"(?:alpha|a)\(\s*([\d.]+)(%?)\s*\)", adjuster)
    parsed = col.parse(color)
    if alpha and parsed:
        value = float(alpha.group(1)) / (100 if alpha.group(2) else 1)
        return f"{col.to_hex(*parsed[:3])}{round(max(0.0, min(1.0, value)) * 255):02x}"
    light = re.fullmatch(r"(?:lightness|l)\(\s*([+\-*]?)\s*([\d.]+)%\s*\)", adjuster)
    if light and parsed:
        amount = float(light.group(2)) / 100
        if light.group(1) == "+":
            return col.shift_lightness(color, amount)
        if light.group(1) == "-":
            return col.shift_lightness(color, -amount)
    return color


def sublime_color(value: Any, variables: dict[str, Any], depth: int = 0) -> str | None:
    """Cor de um esquema ``.sublime-color-scheme``: ``var()``, ``color()`` com ajustes, hex, ``rgb()``, ``hsl()``."""
    if depth > 8 or not isinstance(value, str):
        return None
    text = value.strip()
    var = re.fullmatch(r"var\(\s*([\w-]+)\s*\)", text)
    if var:
        return sublime_color(variables.get(var.group(1)), variables, depth + 1)
    wrapped = re.fullmatch(r"color\((.*)\)", text, re.DOTALL)
    if wrapped:
        tokens = _split_top(wrapped.group(1))
        base = sublime_color(tokens[0], variables, depth + 1) if tokens else None
        if base is None:
            return None
        for adjuster in tokens[1:]:
            base = _adjust(base, adjuster)
        return base
    return text if col.parse(text) is not None else None


def _scheme_fields(globals_: dict[str, Any], resolve) -> dict[str, str | None]:
    pick = lambda *keys: next((c for c in (resolve(globals_.get(k)) for k in keys) if c), None)  # noqa: E731
    bg = pick("background")
    return {
        "bg": bg, "editor_bg": bg, "fg": pick("foreground"), "cursor": pick("caret"),
        "sel_bg": pick("selection"), "sel_fg": pick("selectionForeground", "selection_foreground"),
        "line_hl": pick("lineHighlight", "line_highlight"),
        "gutter_fg": pick("gutterForeground", "gutter_foreground"),
        "accent": pick("find_highlight", "findHighlight"),
    }


def from_tmtheme(raw: bytes, *, theme_id: str, fallback: str):
    data = plistlib.loads(raw)
    name = str(data.get("name") or fallback)
    globals_: dict[str, Any] = {}
    rules: list[tuple[list[str], str]] = []
    for item in data.get("settings") or []:
        if not isinstance(item, dict):
            continue
        settings = as_dict(item.get("settings"))
        scope = item.get("scope")
        if not isinstance(scope, str):
            globals_.update(settings)
        elif isinstance(settings.get("foreground"), str):
            scopes = selector_scopes(scope)
            if scopes:
                rules.append((scopes, settings["foreground"]))
    return from_scope_rules(
        theme_id, name, fields=_scheme_fields(globals_, lambda v: v if col.parse(v) is not None else None), rules=rules
    )


def from_color_scheme(doc: dict[str, Any], *, theme_id: str, fallback: str):
    variables = as_dict(doc.get("variables"))

    def resolve(value: Any) -> str | None:
        return sublime_color(value, variables)

    rules: list[tuple[list[str], str]] = []
    for rule in doc.get("rules") or []:
        if not isinstance(rule, dict) or not isinstance(rule.get("scope"), str):
            continue
        color = resolve(rule.get("foreground"))
        scopes = selector_scopes(rule["scope"])
        if color and scopes:
            rules.append((scopes, color))
    return from_scope_rules(
        theme_id, str(doc.get("name") or fallback), fields=_scheme_fields(as_dict(doc.get("globals")), resolve), rules=rules
    )


# --- snippets ------------------------------------------------------------------------------


def _xml_snippet(raw: bytes) -> list[SnippetSpec]:
    root = parse_xml(raw)
    if root is None:
        return []

    def text_of(tag: str) -> str:
        el = child(root, tag)
        return (el.text or "").strip() if el is not None else ""

    body = child(root, "content")
    content = (body.text or "").strip("\n") if body is not None else ""
    trigger = text_of("tabTrigger")
    if not (trigger and content):
        return []
    return _tm.lang_snippets(text_of("scope"), trigger, content, text_of("description") or trigger)


def _plist_snippet(raw: bytes) -> list[SnippetSpec]:
    data = plistlib.loads(raw)
    if not isinstance(data, dict):
        return []
    trigger, content = data.get("tabTrigger"), data.get("content")
    if not (isinstance(trigger, str) and isinstance(content, str) and trigger and content):
        return []
    return _tm.lang_snippets(str(data.get("scope") or ""), trigger, content, str(data.get("name") or trigger))


def _completions(raw: bytes) -> list[SnippetSpec]:
    data = loads_jsonc(decode(raw))
    if not isinstance(data, dict) or not isinstance(data.get("scope"), str):
        return []
    out: list[SnippetSpec] = []
    for item in data.get("completions") or []:
        if isinstance(item, str):
            trigger, content = item, item
        elif isinstance(item, dict) and isinstance(item.get("trigger"), str):
            trigger = item["trigger"].split("\t")[0]
            content = str(item.get("contents") or trigger)
        else:
            continue
        out.extend(_tm.lang_snippets(data["scope"], trigger, content, trigger))
    return out


# --- código ----------------------------------------------------------------------------------

_COMMAND_BASES = {"TextCommand", "WindowCommand", "ApplicationCommand"}


def command_name(class_name: str) -> str:
    """``FooBarCommand`` vira ``foo_bar``, a regra de nomes de comando do Sublime."""
    base = class_name.removesuffix("Command")
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", base).lower()


def _python_code(bundle: Bundle) -> CodeInfo | None:
    """Comandos do plugin, achados na árvore sintática dos ``.py`` da raiz (nada é importado)."""
    names: list[str] = []
    for rel in (n for n in bundle.with_suffix(".py") if "/" not in n):
        try:
            tree = ast.parse(bundle.text(rel) or "")
        except (SyntaxError, ValueError, RecursionError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in node.bases}
                if bases & _COMMAND_BASES and command_name(node.name) not in names:
                    names.append(command_name(node.name))
    if not names:
        return None
    captions: dict[str, tuple[str, dict[str, Any]]] = {}
    for rel in bundle.with_suffix(".sublime-commands"):
        try:
            entries = loads_jsonc(decode(bundle.read(rel) or b""))
        except (ValueError, RecursionError):
            continue
        for item in entries if isinstance(entries, list) else []:
            if isinstance(item, dict) and isinstance(item.get("command"), str) and isinstance(item.get("caption"), str):
                captions.setdefault(item["command"], (item["caption"], as_dict(item.get("args"))))
    commands = []
    for name in names:
        caption, args = captions.get(name, (name.replace("_", " ").capitalize(), {}))
        commands.append(CodeCommand(name, caption, args=args))
    return CodeInfo(runtime="python", entry=".", commands=commands)


# --- leitura -------------------------------------------------------------------------------


def load_sublime(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    meta = {}
    raw_meta = bundle.read("package-metadata.json")
    if raw_meta:
        try:
            meta = as_dict(json.loads(decode(raw_meta)))
        except ValueError:
            meta = {}
    name = str(meta.get("name") or root.name)
    ext = Extension(
        id=f"sublime.{slug(root.name)}", name=name, version=str(meta.get("version") or "0"), kind="sublime",
        path=root, description=str(meta.get("description") or ""),
    )

    used_ids: set[str] = set()
    for rel in bundle.with_suffix(*_THEME_SUFFIXES)[:_MAX_THEMES]:
        stem = Path(rel).name.split(".")[0]
        theme_id = f"sublime_{slug(name)}_{slug(stem)}"
        while theme_id in used_ids:
            theme_id += "_2"
        used_ids.add(theme_id)
        raw = bundle.read(rel)
        try:
            if raw is None:
                raise ValueError("arquivo grande demais ou ilegível")
            if rel.lower().endswith(".tmtheme"):
                spec = from_tmtheme(raw, theme_id=theme_id, fallback=stem)
            else:
                doc = loads_jsonc(decode(raw))
                if not isinstance(doc, dict):
                    raise ValueError("esquema não é um objeto JSON")
                if doc.get("extends"):
                    ext.warnings.append(f"{Path(rel).name}: 'extends' não é seguido; só as cores deste arquivo valem")
                spec = from_color_scheme(doc, theme_id=theme_id, fallback=stem)
            ext.themes.append(spec)
        except Exception as exc:  # um esquema quebrado não derruba a extensão
            ext.warnings.append(f"esquema ilegível: {Path(rel).name} ({type(exc).__name__})")

    prefs = _tm.preferences_comments([r for r in (bundle.read(p) for p in bundle.with_suffix(".tmpreferences")) if r])
    for rel in bundle.with_suffix(*_SYNTAX_SUFFIXES)[:_MAX_SYNTAXES]:
        raw = bundle.read(rel)
        stem = Path(rel).name.split(".")[0]
        try:
            if raw is None:
                raise ValueError("arquivo grande demais ou ilegível")
            if rel.lower().endswith(".sublime-syntax"):
                doc = _tm.load_sublime_syntax(decode(raw))
                if doc.get("hidden"):
                    continue
                if doc.get("extends"):
                    ext.warnings.append(f"{Path(rel).name}: sintaxe que estende outra; só as regras próprias valem")
                grammar = _tm.syntax_to_grammar(doc)
                grammar["scopeName"], grammar["name"] = doc.get("scope", ""), doc.get("name") or stem
                exts = [str(e) for e in doc.get("file_extensions") or [] if isinstance(e, (str, int))]
                _tm.language_from_grammar(grammar, ext, known, fallback=stem, extensions=exts, comments=prefs)
            else:
                grammar = textmate.load_grammar(raw)
                _tm.language_from_grammar(grammar, ext, known, fallback=stem, comments=prefs)
        except Exception as exc:
            ext.warnings.append(f"sintaxe ilegível: {Path(rel).name} ({type(exc).__name__})")

    skipped = 0
    for rel in bundle.with_suffix(*_SNIPPET_SUFFIXES)[:_MAX_SNIPPETS]:
        raw = bundle.read(rel)
        if raw is None:
            continue
        try:
            lower = rel.lower()
            if lower.endswith(".sublime-snippet"):
                found = _xml_snippet(raw)
            elif lower.endswith(".tmsnippet"):
                found = _plist_snippet(raw)
            else:
                found = _completions(raw)
        except Exception:
            ext.warnings.append(f"snippet ilegível: {Path(rel).name}")
            continue
        if found:
            ext.snippets.extend(found)
        else:
            skipped += 1
    if skipped:
        ext.warnings.append(f"{skipped} snippet(s) sem gatilho ou sem linguagem reconhecida foram ignorados")

    for suffix, label in _IGNORED_SUFFIXES.items():
        if bundle.with_suffix(suffix) and label not in ext.ignored:
            ext.ignored.append(label)
    if [n for n in bundle.with_suffix(".py") if "/" not in n]:
        ext.ignored.append("código Python do plugin (só roda se a execução de código for liberada)")
    ext.code = _python_code(bundle)
    return ext


registry.register(Format(
    "sublime", "Sublime Text / TextMate", _is_sublime, load_sublime, priority=40,
    suffixes=(".sublime-package", ".sublime-color-scheme", ".tmtheme", ".sublime-syntax", ".tmlanguage",
              ".sublime-snippet", ".tmsnippet", ".sublime-completions", ".tmbundle"),
    provides="esquemas de cores, sintaxes, snippets e comentários",
))
