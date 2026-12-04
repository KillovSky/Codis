"""Kate e KDE (KSyntaxHighlighting): temas ``.theme`` (JSON) e definições de sintaxe ``.xml``."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import registry
from ..common import decode, simple_tokens, title_of
from ..jsonc import as_dict
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..safexml import child, children, descendants, local, parse_xml_entities
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 300
_STYLES = {
    "t_keyword": ("Keyword", "ControlFlow"), "t_string": ("String", "SpecialString"), "t_comment": ("Comment",),
    "t_number": ("DecVal", "BaseN", "Float"), "t_func": ("Function",), "t_type": ("DataType",),
    "t_class": ("DataType",), "t_constant": ("Constant",), "t_variable": ("Variable",), "t_builtin": ("BuiltIn",),
    "t_operator": ("Operator",), "t_decorator": ("Preprocessor", "Attribute"), "t_escape": ("Char", "SpecialChar"),
    "t_regex": ("SpecialString",),
}


def _is_theme_text(text: str) -> bool:
    return '"text-styles"' in text and '"editor-colors"' in text


def _theme_files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".theme", ".json")[:_MAX_FILES]:
        raw = bundle.read(rel)
        if raw and b'"text-styles"' in raw and b'"editor-colors"' in raw:
            out.append(rel)
    return out


def _syntax_files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(".xml")[:600]:
        head = (bundle.read(rel) or b"")[:2500]
        if b"<language" in head and b"kateversion" in head:
            out.append(rel)
    return out


def _is_kate(root: Path) -> bool:
    bundle = Bundle(root)
    return bool(_theme_files(bundle) or _syntax_files(bundle))


def from_theme(text: str, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    doc = json.loads(text.lstrip("\ufeff"))
    styles, editor = as_dict(doc.get("text-styles")), as_dict(doc.get("editor-colors"))
    normal = as_dict(styles.get("Normal"))

    def fg(style: str) -> str | None:
        value = as_dict(styles.get(style)).get("text-color")
        return value if isinstance(value, str) else None

    fields: dict[str, str | None] = {
        "fg": fg("Normal"), "bg": editor.get("BackgroundColor") or normal.get("background-color"),
        "editor_bg": editor.get("BackgroundColor"), "sel_bg": editor.get("TextSelection"),
        "line_hl": editor.get("CurrentLine"), "gutter_fg": editor.get("LineNumbers"),
        "gutter_active_fg": editor.get("CurrentLineNumber"), "sidebar_bg": editor.get("IconBorder"),
        "cursor": fg("Normal"),
    }
    for target, names in _STYLES.items():
        fields[target] = next((c for c in (fg(n) for n in names) if c), None)
    if not (fields["bg"] and fields["fg"]):
        return None
    name = str(as_dict(doc.get("metadata")).get("name") or fallback)
    return assemble(theme_id, name, {k: v for k, v in fields.items() if isinstance(v, str)})


def language_from_syntax(raw: bytes, known: set[str]) -> LanguageSpec | None:
    root = parse_xml_entities(raw)
    if root is None or local(root.tag) != "language":
        return None
    name = root.get("name") or ""
    lid = slug(name).replace("_", "-")
    exts = [f".{e.lstrip('*.').lower()}" for e in (root.get("extensions") or "").split(";") if e.strip("*. ")]
    if not lid or lid in known or not exts:
        return None
    line, block = None, None
    for comment in descendants(root, "comment"):
        if comment.get("name") == "singleLine" and comment.get("start"):
            line = comment.get("start")
        elif comment.get("name") == "multiLine" and comment.get("start") and comment.get("end"):
            block = (comment.get("start") or "", comment.get("end") or "")
    buckets: dict[str, list[str]] = {"kw": [], "type": [], "const": [], "builtin": []}
    highlighting = child(root, "highlighting")
    for lst in children(highlighting, "list") if highlighting is not None else []:
        label = (lst.get("name") or "").lower()
        key = "type" if "type" in label else "const" if re.search(r"bool|const|null|literal", label) else \
            "builtin" if re.search(r"builtin|function|library|std", label) else "kw"
        buckets[key].extend(i.text.strip() for i in children(lst, "item") if i.text and i.text.strip().isidentifier())
    tokens, kws = simple_tokens(line_comment=line, block_comment=block, keywords=buckets["kw"], constants=buckets["const"],
                                builtins=buckets["builtin"], types=buckets["type"])
    return LanguageSpec(id=lid, label=name or title_of(lid), extensions=exts, comment=line, comment_block=block,
                        patterns=tokens, keywords=kws)


def load_kate(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"kate.{slug(root.name)}", name=root.name, version="0", kind="kate", path=root)
    for rel in _theme_files(bundle):
        stem = Path(rel).stem
        try:
            spec = from_theme(decode(bundle.read(rel) or b""), theme_id=f"kate_{slug(stem)}", fallback=title_of(stem))
        except (ValueError, RecursionError):
            spec = None
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append(f"{Path(rel).name}: tema ilegível")
    for rel in _syntax_files(bundle):
        lang = language_from_syntax(bundle.read(rel) or b"", known)
        if lang and not any(x.id == lang.id for x in ext.languages):
            ext.languages.append(lang)
    return ext


registry.register(Format(
    "kate", "Kate / KDE", _is_kate, load_kate, priority=62, suffixes=(".theme", ".json"),
    provides="temas e sintaxes (listas de palavras e comentários)",
))
