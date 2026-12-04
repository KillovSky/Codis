"""Geany: esquemas de cores (``colorschemes/*.conf``) e definições de tipos de arquivo (``filetypes.*``)."""

from __future__ import annotations

import configparser
import re
from pathlib import Path

from .. import colors as col
from .. import registry
from ..common import decode, simple_tokens, title_of
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 300
_STYLES = {
    "t_comment": ("comment", "comment_line", "comment_doc"), "t_number": ("number", "number_1"),
    "t_string": ("string", "string_1"), "t_type": ("type",), "t_class": ("class", "type"), "t_func": ("function",),
    "t_keyword": ("keyword", "keyword_1"), "t_builtin": ("keyword_2", "identifier_2"), "t_operator": ("operator",),
    "t_decorator": ("decorator", "preprocessor"), "t_regex": ("regex",), "t_variable": ("identifier", "identifier_1"),
}


def _parser(text: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",), comment_prefixes=("#",), allow_no_value=True)
    cp.optionxform = str  # type: ignore[assignment,method-assign]
    cp.read_string(text)
    return cp


def _is_scheme(text: str) -> bool:
    return "[named_styles]" in text or "[theme_info]" in text


def _is_filetype(rel: str, text: str) -> bool:
    return Path(rel).name.startswith("filetypes.") and ("[keywords]" in text or "[settings]" in text)


def _candidates(bundle: Bundle) -> list[tuple[str, str]]:
    out = []
    for rel in bundle.names():
        low = rel.lower()
        if not (low.endswith((".conf", ".in")) or Path(rel).name.startswith("filetypes.")):
            continue
        text = bundle.text(rel) or ""
        if len(text) < 400_000 and (_is_scheme(text) or _is_filetype(rel, text)):
            out.append((rel, text))
        if len(out) >= _MAX_FILES:
            break
    return out


def _is_geany(root: Path) -> bool:
    return bool(_candidates(Bundle(root)))


def from_scheme(text: str, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    cp = _parser(text)
    colors = dict(cp["named_colors"]) if cp.has_section("named_colors") else {}
    styles = dict(cp["named_styles"]) if cp.has_section("named_styles") else {}
    name = cp.get("theme_info", "name", fallback=fallback) if cp.has_section("theme_info") else fallback

    def color(token: str, depth: int = 0) -> str | None:
        token = token.strip()
        if not token or depth > 6:
            return None
        if token.startswith("#"):
            return token if col.parse(token) else None
        return color(colors[token], depth + 1) if token in colors else None

    def fields_of(style: str, depth: int = 0) -> tuple[str | None, str | None]:
        value = styles.get(style)
        if value is None or depth > 6:
            return None, None
        parts = value.split(";")
        head = parts[0].split(",")[0].strip()
        fg = color(head)
        alias = fields_of(head, depth + 1) if fg is None and head in styles else (None, None)
        bg = color(parts[1].split(",")[0]) if len(parts) > 1 else None
        return fg or alias[0], bg or alias[1]

    out: dict[str, str | None] = {}
    out["fg"], out["bg"] = fields_of("default")
    out["editor_bg"] = out["bg"]
    out["sel_fg"], out["sel_bg"] = fields_of("selection")
    out["line_hl"] = fields_of("current_line")[1]
    out["gutter_fg"] = fields_of("margin_line_number")[0]
    out["cursor"] = fields_of("caret")[0]
    for target, names in _STYLES.items():
        for style in names:
            fg = fields_of(style)[0]
            if fg:
                out[target] = fg
                break
    if not (out["bg"] and out["fg"]):
        return None
    return assemble(theme_id, name, out)


def language_from_filetype(rel: str, text: str, known: set[str]) -> LanguageSpec | None:
    cp = _parser(text)
    name = Path(rel).name.split(".", 1)[1].split(".")[0] if "." in Path(rel).name else ""
    lid = slug(name).replace("_", "-")
    exts = [f".{e.lower()}" for e in re.split(r"[;\s]+", cp.get("settings", "extension", fallback="")) if e]
    if not lid or lid in known or not exts:
        return None
    line = cp.get("settings", "comment_single", fallback="").replace("\\s", " ").strip() or None
    open_, close = cp.get("settings", "comment_open", fallback="").strip(), cp.get("settings", "comment_close", fallback="").strip()
    block = (open_, close) if open_ and close else None
    words: list[str] = []
    types: list[str] = []
    if cp.has_section("keywords"):
        for key, value in cp["keywords"].items():
            bucket = types if "type" in key.lower() else words
            bucket.extend(w for w in (value or "").split() if w.isidentifier())
    tokens, kws = simple_tokens(line_comment=line, block_comment=block, keywords=words, types=types)
    return LanguageSpec(id=lid, label=title_of(lid), extensions=exts, comment=line, comment_block=block, patterns=tokens, keywords=kws)


def load_geany(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"geany.{slug(root.name)}", name=root.name, version="0", kind="geany", path=root)
    used: set[str] = set()
    for rel, text in _candidates(bundle):
        try:
            if _is_scheme(text):
                spec = from_scheme(text, theme_id=f"geany_{slug(Path(rel).stem)}", fallback=title_of(Path(rel).stem))
                if spec and spec.id not in used:
                    used.add(spec.id)
                    ext.themes.append(spec)
                elif spec is None:
                    ext.warnings.append(f"{Path(rel).name}: esquema sem cor de texto e de fundo")
            else:
                lang = language_from_filetype(rel, decode(text.encode()), known)
                if lang and not any(x.id == lang.id for x in ext.languages):
                    ext.languages.append(lang)
        except configparser.Error as exc:
            ext.warnings.append(f"{Path(rel).name}: arquivo ilegível ({type(exc).__name__})")
    return ext


registry.register(Format(
    "geany", "Geany", _is_geany, load_geany, priority=61, suffixes=(".conf",),
    provides="esquemas de cores e tipos de arquivo",
))
