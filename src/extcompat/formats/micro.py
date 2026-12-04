"""micro: esquemas de cores (``colorschemes/*.micro``) e sintaxes (``syntax/*.yaml``)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .. import registry, textmate, yamlite
from ..common import decode, title_of
from ..jsonc import as_dict
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug
from ._util import ansi_color

_MAX_FILES = 300
_LINK = re.compile(r'^\s*color-link\s+([\w.-]+)\s+"([^"]*)"', re.MULTILINE)
_GROUPS = {
    "t_comment": ("comment",), "t_string": ("constant.string", "string"), "t_number": ("constant.number", "constant"),
    "t_constant": ("constant", "constant.bool"), "t_keyword": ("statement", "keyword"), "t_type": ("type",),
    "t_variable": ("identifier",), "t_decorator": ("preproc", "special"), "t_operator": ("symbol", "symbol.operator"),
    "t_escape": ("constant.specialChar", "constant.string.char"), "t_tag": ("symbol.tag",),
}
_SCOPE = {
    "statement": "keyword.control", "keyword": "keyword.control", "constant.string": "string.quoted", "string": "string.quoted",
    "constant.number": "constant.numeric", "constant": "constant.language", "comment": "comment", "type": "entity.name.type",
    "preproc": "meta.preprocessor", "identifier.class": "entity.name.type", "constant.bool": "constant.language",
}


def _color_files(bundle: Bundle) -> list[str]:
    return list(bundle.with_suffix(".micro")[:_MAX_FILES])


def _syntax_files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".yaml", ".yml")[:_MAX_FILES]:
        head = (bundle.read(rel) or b"")[:3000]
        if b"filetype:" in head and b"rules:" in (bundle.read(rel) or b"")[:60000]:
            out.append(rel)
    return out


def _is_micro(root: Path) -> bool:
    bundle = Bundle(root)
    return bool(_color_files(bundle) or _syntax_files(bundle))


def _pair(value: str) -> tuple[str | None, str | None]:
    words = [w for w in value.split() if w not in ("bold", "italic", "underline", "reverse")]
    spec = words[-1] if words else ""
    fg, _, bg = spec.partition(",")

    def conv(tok: str) -> str | None:
        tok = tok.strip()
        return tok if tok.startswith("#") and len(tok) in (4, 7) else ansi_color(tok)

    return conv(fg), conv(bg)


def from_colorscheme(text: str, *, theme_id: str, name: str) -> ThemeSpec | None:
    links = {m.group(1): _pair(m.group(2)) for m in _LINK.finditer(text)}
    fg, bg = links.get("default", (None, None))
    fields: dict[str, str | None] = {"fg": fg, "bg": bg, "editor_bg": bg, "cursor": fg}
    fields["line_hl"] = links.get("cursor-line", (None, None))[1]
    fields["gutter_fg"], fields["sidebar_bg"] = links.get("line-number", (None, None))
    fields["sel_bg"] = links.get("selection", (None, None))[1]
    for target, groups in _GROUPS.items():
        fields[target] = next((links[g][0] for g in groups if g in links and links[g][0]), None)
    if not (fields["bg"] and fields["fg"]):
        return None
    return assemble(theme_id, name, fields)


def language_from_syntax(text: str, known: set[str]) -> LanguageSpec | None:
    doc = yamlite.loads(text)
    if not isinstance(doc, dict):
        return None
    lid = slug(str(doc.get("filetype") or "")).replace("_", "-")
    detect = as_dict(doc.get("detect"))
    pattern = str(detect.get("filename") or "")
    exts = [f".{e.lower()}" for e in re.findall(r"\\\.\(?([\w|]+)\)?\$?", pattern) for e in e.split("|")]
    if not lid or lid in known or not exts:
        return None
    patterns: list[dict[str, Any]] = []

    def scope_of(group: str) -> str | None:
        return _SCOPE.get(group)

    for rule in doc.get("rules") or []:
        if not isinstance(rule, dict) or len(rule) != 1:
            continue
        (group, value), = rule.items()
        scope = scope_of(str(group))
        if not scope:
            continue
        if isinstance(value, str):
            patterns.append({"name": scope, "match": value})
        elif isinstance(value, dict) and isinstance(value.get("start"), str) and isinstance(value.get("end"), str):
            patterns.append({"name": scope, "begin": value["start"], "end": value["end"]})
    spec = LanguageSpec(id=lid, label=title_of(lid), extensions=sorted(set(exts)))
    spec.patterns, spec.keywords = textmate.grammar_to_tokens({"patterns": patterns})
    return spec


def load_micro(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"micro.{slug(root.name)}", name=root.name, version="0", kind="micro", path=root)
    for rel in _color_files(bundle):
        stem = Path(rel).stem
        spec = from_colorscheme(decode(bundle.read(rel) or b""), theme_id=f"micro_{slug(stem)}", name=title_of(stem))
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append(f"{Path(rel).name}: esquema sem 'default'")
    for rel in _syntax_files(bundle):
        try:
            lang = language_from_syntax(decode(bundle.read(rel) or b""), known)
        except (ValueError, RecursionError) as exc:
            ext.warnings.append(f"{Path(rel).name}: sintaxe ilegível ({exc})")
            continue
        if lang and not any(x.id == lang.id for x in ext.languages):
            ext.languages.append(lang)
    return ext


registry.register(Format(
    "micro", "micro", _is_micro, load_micro, priority=66, suffixes=(".micro",), provides="esquemas de cores e sintaxes",
))
