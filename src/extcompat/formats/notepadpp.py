"""Notepad++: temas (``themes/*.xml``) e linguagens definidas pelo usuário (``userDefineLang.xml``)."""

from __future__ import annotations

import re
from pathlib import Path

from .. import registry
from ..common import simple_tokens, title_of
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..safexml import child, children, descendants, parse_xml
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 150
_WORDS = {
    "t_keyword": ("KEYWORDS", "INSTRUCTION WORD", "WORD", "KEYWORD", "STATEMENT"),
    "t_comment": ("COMMENT LINE", "COMMENT", "COMMENTLINE", "COMMENT BLOCK", "COMMENTS"),
    "t_string": ("STRING", "DOUBLE QUOTE STRING", "STRING1"),
    "t_number": ("NUMBER", "NUMBERS"),
    "t_class": ("CLASS NAME", "TYPE WORD", "CLASSNAME"),
    "t_type": ("TYPE WORD", "CLASS NAME", "TYPES"),
    "t_func": ("DEF NAME", "FUNCTION NAME", "FUNCTION", "FUNCTIONS"),
    "t_operator": ("OPERATOR", "OPERATORS"),
    "t_decorator": ("DECORATOR", "PREPROCESSOR"),
    "t_builtin": ("KEYWORDS 2", "WORD2", "KEYWORD2", "BUILTIN"),
}
_PREFERRED_LEXERS = ("python", "cpp", "javascript", "java")


def _head(bundle: Bundle, rel: str) -> bytes:
    return (bundle.read(rel) or b"")[:4000]


def _files(bundle: Bundle) -> list[str]:
    return [r for r in bundle.with_suffix(".xml")[:400] if b"<NotepadPlus" in _head(bundle, r)]


def _is_npp(root: Path) -> bool:
    bundle = Bundle(root)
    return bool(_files(bundle))


def _color(value: str | None) -> str | None:
    value = (value or "").strip()
    return f"#{value}" if re.fullmatch(r"[0-9A-Fa-f]{6}", value) else None


def from_theme(raw: bytes, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    root = parse_xml(raw)
    if root is None:
        return None
    widgets = {w.get("name"): w for w in descendants(root, "WidgetStyle")}

    def widget(name: str, attr: str) -> str | None:
        el = widgets.get(name)
        return _color(el.get(attr)) if el is not None else None

    default = widgets.get("Default Style")
    if default is None:
        default = widgets.get("Global override")
    if default is None:
        return None
    fields: dict[str, str | None] = {
        "fg": _color(default.get("fgColor")), "bg": _color(default.get("bgColor")),
        "editor_bg": _color(default.get("bgColor")),
        "line_hl": widget("Current line background colour", "bgColor"),
        "sel_bg": widget("Selected text colour", "bgColor"), "sel_fg": widget("Selected text colour", "fgColor"),
        "cursor": widget("Caret colour", "fgColor"), "gutter_fg": widget("Line number margin", "fgColor"),
    }
    lexers = {lx.get("name"): lx for lx in descendants(root, "LexerType")}
    lexer = next((lexers[n] for n in _PREFERRED_LEXERS if n in lexers), next(iter(lexers.values()), None))
    if lexer is not None:
        styles = {(w.get("name") or "").upper(): w for w in children(lexer, "WordsStyle")}
        for target, names in _WORDS.items():
            for name in names:
                if name in styles and _color(styles[name].get("fgColor")):
                    fields[target] = _color(styles[name].get("fgColor"))
                    break
    if not (fields["bg"] and fields["fg"]):
        return None
    return assemble(theme_id, fallback, fields)


def languages_from_udl(raw: bytes, known: set[str]) -> list[LanguageSpec]:
    root = parse_xml(raw)
    out: list[LanguageSpec] = []
    for lang in descendants(root, "UserLang") if root is not None else []:
        name = lang.get("name") or ""
        lid = slug(name).replace("_", "-")
        exts = [f".{e.lstrip('.').lower()}" for e in (lang.get("ext") or "").split() if e.strip(". ")]
        if not lid or lid in known or not exts:
            continue
        lists = child(lang, "KeywordLists")
        line, block_open, block_close = None, None, None
        words: list[str] = []
        for kw in children(lists, "Keywords") if lists is not None else []:
            text = kw.text or ""
            if kw.get("name") == "Comments":
                for num, value in re.findall(r"0([0-6])(\S*)", text):
                    if num == "0" and value:
                        line = value
                    elif num == "3" and value:
                        block_open = value
                    elif num == "4" and value:
                        block_close = value
            elif (kw.get("name") or "").startswith("Keywords"):
                words.extend(w for w in text.split() if w.isidentifier())
        block = (block_open, block_close) if block_open and block_close else None
        tokens, kws = simple_tokens(line_comment=line, block_comment=block, keywords=words)
        out.append(LanguageSpec(id=lid, label=name or title_of(lid), extensions=exts, comment=line,
                                comment_block=block, patterns=tokens, keywords=kws))
    return out


def load_npp(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"notepadpp.{slug(root.name)}", name=root.name, version="0", kind="notepadpp", path=root)
    used: set[str] = set()
    for rel in _files(bundle)[:_MAX_FILES]:
        raw = bundle.read(rel) or b""
        stem = Path(rel).stem
        if b"<UserLang" in raw:
            ext.languages.extend(lg for lg in languages_from_udl(raw, known) if not any(x.id == lg.id for x in ext.languages))
        if b"<LexerStyles" in raw:
            theme_id = f"npp_{slug(stem)}"
            spec = from_theme(raw, theme_id=theme_id, fallback=stem)
            if spec and spec.id not in used:
                used.add(spec.id)
                ext.themes.append(spec)
            elif spec is None:
                ext.warnings.append(f"{Path(rel).name}: tema sem estilo padrão")
    return ext


registry.register(Format(
    "notepadpp", "Notepad++", _is_npp, load_npp, priority=60, suffixes=(".xml",),
    provides="temas e linguagens definidas pelo usuário",
))
