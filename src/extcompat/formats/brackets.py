"""Brackets e temas do CodeMirror: cores a partir de CSS/LESS (``.cm-s-*``) e linguagens de ``defineLanguage``."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import lessish, registry
from ..common import decode, simple_tokens, title_of
from ..jsonc import as_dict
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 200
_TOKEN_FIELDS = {
    "t_keyword": ("cm-keyword",),
    "t_string": ("cm-string",),
    "t_regex": ("cm-string-2",),
    "t_comment": ("cm-comment",),
    "t_number": ("cm-number",),
    "t_func": ("cm-def",),
    "t_type": ("cm-variable-3", "cm-type"),
    "t_variable": ("cm-variable", "cm-variable-2"),
    "t_operator": ("cm-operator",),
    "t_decorator": ("cm-meta",),
    "t_constant": ("cm-atom",),
    "t_builtin": ("cm-builtin",),
    "t_tag": ("cm-tag",),
    "t_attr": ("cm-attribute", "cm-property"),
    "t_heading": ("cm-header",),
    "t_link": ("cm-link",),
    "t_invalid": ("cm-error",),
}
_DEFINE = re.compile(r"""defineLanguage\(\s*["']([\w+#-]+)["']\s*,\s*\{(.*?)\}\s*\)""", re.DOTALL)


def _package(bundle: Bundle) -> dict[str, Any]:
    raw = bundle.read("package.json")
    try:
        return as_dict(json.loads(decode(raw))) if raw else {}
    except ValueError:
        return {}


def _codemirror_css(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".css", ".less")[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and b".cm-s-" in raw:
            out.append(rel)
    return out


def _is_brackets(root: Path) -> bool:
    bundle = Bundle(root)
    pkg = _package(bundle)
    if "brackets" in as_dict(pkg.get("engines")):
        return True
    if pkg and not pkg.get("engines") and as_dict(pkg.get("theme")).get("file"):
        return True
    return not pkg and bool(_codemirror_css(bundle))


def theme_from_codemirror(text: str, *, theme_id: str, name: str, dark: bool | None = None) -> ThemeSpec | None:
    table = lessish.variables(text)
    rules = lessish.parse_rules(text, table)
    fields: dict[str, str | None] = {}
    by_class: dict[str, str] = {}
    for selector, decl in rules:
        for sel in selector.split(","):
            last = sel.strip().split()[-1] if sel.strip() else ""
            classes = re.findall(r"\.([\w-]+)", last)
            color = decl.get("color")
            if color and lessish.col.parse(color) is not None:
                for cls in classes:
                    if cls.startswith("cm-") and not cls.startswith("cm-s-"):
                        by_class[cls] = color
            bg = decl.get("background") or decl.get("background-color")
            if "CodeMirror" in sel and not re.search(r"CodeMirror-\w", sel.split()[-1]) and "cm-" not in last.replace("cm-s-", ""):
                if bg and lessish.col.parse(bg):
                    fields["bg"] = fields["editor_bg"] = bg
                if color and lessish.col.parse(color):
                    fields["fg"] = color
            elif "CodeMirror-selected" in last and bg:
                fields["sel_bg"] = bg
            elif "CodeMirror-gutters" in last and bg:
                fields["sidebar_bg"] = bg
            elif "CodeMirror-linenumber" in last and color:
                fields["gutter_fg"] = color
            elif "CodeMirror-activeline-background" in last and bg:
                fields["line_hl"] = bg
            elif "CodeMirror-cursor" in last:
                border = decl.get("border-left", "")
                m = re.search(r"(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|hsla?\([^)]*\))", border)
                if m:
                    fields["cursor"] = m.group(1)
    for target, classes in _TOKEN_FIELDS.items():
        found = next((by_class[c] for c in classes if c in by_class), None)
        if found:
            fields[target] = found
    if not (fields.get("bg") or fields.get("fg")):
        return None
    return assemble(theme_id, name, fields, dark)


def _list_of(value: str, key: str) -> list[str]:
    m = re.search(rf"{key}\s*:\s*\[(.*?)\]", value, re.DOTALL)
    return re.findall(r"""["']([^"']+)["']""", m.group(1)) if m else []


def languages_from_js(text: str, known: set[str]) -> list[LanguageSpec]:
    """``LanguageManager.defineLanguage`` lido como texto: o JavaScript não é executado."""
    out: list[LanguageSpec] = []
    for lid, body in _DEFINE.findall(text):
        lid = lid.lower()
        exts = [f".{e.lstrip('.').lower()}" for e in _list_of(body, "fileExtensions")]
        if lid in known or not exts:
            continue
        line = _list_of(body, "lineComment")
        block = _list_of(body, "blockComment")
        name = re.search(r"""name\s*:\s*["']([^"']+)["']""", body)
        tokens, kws = simple_tokens(line_comment=line[0] if line else None, block_comment=(block[0], block[1]) if len(block) == 2 else None)
        out.append(LanguageSpec(
            id=lid, label=name.group(1) if name else title_of(lid), extensions=exts,
            comment=line[0].strip() if line else None, comment_block=(block[0], block[1]) if len(block) == 2 else None,
            patterns=tokens, keywords=kws,
        ))
    return out


def load_brackets(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    pkg = _package(bundle)
    name = str(pkg.get("title") or pkg.get("name") or root.name)
    ext = Extension(
        id=f"brackets.{slug(str(pkg.get('name') or root.name))}", name=name, version=str(pkg.get("version") or "0"),
        kind="brackets", path=root, description=str(pkg.get("description") or ""),
    )
    theme_meta = as_dict(pkg.get("theme"))
    css_files = _codemirror_css(bundle)
    declared = theme_meta.get("file")
    if isinstance(declared, str) and bundle.has(declared.lstrip("./")) and declared.lstrip("./") not in css_files:
        css_files.append(declared.lstrip("./"))
    for rel in css_files:
        stem = Path(rel).stem
        label = name if len(css_files) == 1 and pkg else title_of(stem)
        spec = theme_from_codemirror(
            bundle.text(rel) or "", theme_id=f"brackets_{slug(name)}_{slug(stem)}", name=label,
            dark=theme_meta.get("dark") if isinstance(theme_meta.get("dark"), bool) else None,
        )
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append(f"{Path(rel).name}: nenhuma cor de tema encontrada")
    for rel in bundle.with_suffix(".js")[:_MAX_FILES]:
        raw = bundle.text(rel)
        if raw and "defineLanguage" in raw:
            ext.languages.extend(lg for lg in languages_from_js(raw, known) if not any(x.id == lg.id for x in ext.languages))
    if any(n.endswith(".js") for n in bundle.names()[:2000]) and not theme_meta:
        ext.ignored.append("código JavaScript da extensão (usa a API do Brackets, não é executado)")
    return ext


registry.register(Format(
    "brackets", "Brackets / CodeMirror", _is_brackets, load_brackets, priority=11,
    suffixes=(".css", ".less"),
    provides="temas do CodeMirror e linguagens declaradas",
))
