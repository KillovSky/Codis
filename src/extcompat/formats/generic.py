"""Leitor heurístico: tenta extrair um tema de arquivos de formato desconhecido.

Para editores que o Codis não conhece, procura cores escritas por extenso (``#rrggbb``,
``0xrrggbb``, ``rgb()``, ``"rrggbb"`` entre aspas) e deduz o papel de cada uma pelo nome que
aparece ao lado: o atributo XML, a chave, a variável ou o grupo de realce (``keyword``,
``comment``, ``background``...). É uma aproximação: serve para esquemas de cores de qualquer
editor cujo arquivo diga o que cada cor é. O resultado sempre vem com um aviso para conferir.
"""

from __future__ import annotations

import re
from pathlib import Path

from .. import colors as col
from .. import registry
from ..common import decode, title_of
from ..model import Extension, ThemeSpec
from ..registry import Format
from ..sources import Bundle
from ..themes import assemble, slug

_SUFFIXES = (".xml", ".json", ".toml", ".yaml", ".yml", ".ini", ".conf", ".cfg", ".css", ".less", ".lua", ".vim", ".el",
             ".theme", ".scheme", ".colors", ".txt", ".plist", ".colorscheme", ".properties", ".kak", ".tmux", ".sh")
_MAX_FILES = 80
_MAX_BYTES = 400_000
_COLOR = re.compile(
    r"""(?P<a>\#[0-9A-Fa-f]{8}|\#[0-9A-Fa-f]{6}|\#[0-9A-Fa-f]{3})(?![0-9A-Za-z])"""
    r"""|(?P<x>0x[0-9A-Fa-f]{6})(?![0-9A-Za-z])"""
    r"""|(?P<f>(?:rgba?|hsla?)\([^)]*\))"""
    r"""|["'](?P<q>[0-9A-Fa-f]{6})["']"""
)
_BG = {"background", "bg", "back", "paper", "backcolor", "backcolour"}
_FG = {"foreground", "fg", "fore", "color", "colour", "forecolor", "forecolour"}
_SELECT = {"select", "selection", "selected"}
_SYNTAX: list[tuple[str, set[str]]] = [
    ("t_comment", {"comment", "comments", "rem", "doc"}),
    ("t_string", {"string", "strings", "str", "quote", "char", "character"}),
    ("t_number", {"number", "numbers", "numeric", "digit", "float", "integer", "decimal", "num"}),
    ("t_keyword", {"keyword", "keywords", "reserved", "storage", "statement", "instruction", "conditional", "control", "kw"}),
    ("t_func", {"function", "functions", "func", "method", "funcname", "defname"}),
    ("t_type", {"type", "types", "class", "classname", "struct", "interface", "enum", "datatype"}),
    ("t_constant", {"constant", "constants", "boolean", "bool", "atom", "literal"}),
    ("t_variable", {"variable", "variables", "identifier", "parameter", "param", "var"}),
    ("t_operator", {"operator", "operators", "symbol", "punctuation", "delimiter"}),
    ("t_builtin", {"builtin", "support", "library", "special"}),
    ("t_tag", {"tag", "tags", "element"}),
    ("t_attr", {"attribute", "attr", "property"}),
    ("t_decorator", {"decorator", "annotation", "preprocessor", "preproc", "macro", "directive", "meta"}),
    ("t_regex", {"regex", "regexp"}),
    ("t_escape", {"escape"}),
    ("t_link", {"link", "url", "hyperlink"}),
    ("t_heading", {"heading", "header", "title"}),
]
_MIN_SYNTAX = 3


def _words(text: str) -> set[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return set(re.findall(r"[a-z]+", spaced.lower()))


def _is_bg(w: set[str]) -> bool:
    return bool(w & _BG) or any(t.endswith(("bg", "background")) and len(t) > 2 for t in w)


def _is_fg(w: set[str]) -> bool:
    return bool(w & _FG) or any(t.endswith(("fg", "foreground")) and len(t) > 2 for t in w)


def _context(text: str, start: int, end: int) -> tuple[str, str]:
    """(chave imediatamente antes da cor, resto do elemento XML ou da linha)."""
    lt, gt = text.rfind("<", 0, start), text.rfind(">", 0, start)
    if lt > gt:
        stop = text.find(">", end)
        scope_start, scope_end = lt, stop if stop != -1 else min(len(text), end + 200)
    else:
        scope_start = text.rfind("\n", 0, start) + 1
        nxt = text.find("\n", end)
        scope_end = nxt if nxt != -1 else len(text)
    before = text[scope_start:start]
    key = re.search(r"([\w.\-]+)\s*[:=]\s*[\"']?\s*$", before)
    label = key.group(1) if key else ""
    rest = text[scope_start:start][: len(before) - len(key.group(0))] + text[end:scope_end] if key else text[scope_start:start] + text[end:scope_end]
    rest = _COLOR.sub(" ", rest)
    return label, rest[:240]


def harvest(text: str) -> dict[str, str]:
    """Campos do tema encontrados no texto (primeira ocorrência de cada papel)."""
    found: dict[str, str] = {}
    for m in _COLOR.finditer(text):
        raw = m.group("a") or (("#" + m.group("x")[2:]) if m.group("x") else None) or m.group("f") or ("#" + m.group("q"))
        if col.parse(raw) is None:
            continue
        label, rest = _context(text, m.start(), m.end())
        lw, words = _words(label), _words(rest)
        bg = _is_bg(lw)
        fg_label = _is_fg(lw) and not bg  # "bgColor" tem "color" mas é fundo
        fg = fg_label or not bg
        role: str | None = None
        if words & _SELECT or lw & _SELECT:
            role = "sel_fg" if fg_label else "sel_bg"
        elif (words | lw) & {"caret", "cursor"} and "line" not in words | lw:
            role = "cursor"
        elif (words | lw) & {"gutter", "margin", "linenr", "linenumber", "linenumbers"} or ("line" in words | lw and (words | lw) & {"number", "numbers", "nr"}):
            role = "sidebar_bg" if bg else "gutter_fg"
        elif "cursorline" in words | lw or "currentline" in words | lw or ("line" in words | lw and (words | lw) & {"highlight", "hl", "current", "active"}):
            role = "line_hl"
        else:
            for field_name, vocab in _SYNTAX:
                if (words | lw) & vocab:
                    role = field_name if (fg and not bg) or (not bg) else None
                    break
            else:
                generic_words = words | lw
                if bg:
                    role = "bg" if generic_words & (_BG | {"normal", "default", "text", "editor", "main", "base", "global", "style"}) or _is_bg(generic_words) else None
                elif generic_words & {"normal", "default", "text", "plain", "foreground", "main", "base", "global", "style"} or _is_fg(generic_words):
                    role = "fg"
        if role and role not in found:
            found[role] = raw
    return found


def _contrast(a: str, b: str) -> float:
    def lum(value: str) -> float:
        r, g, bl, _ = col.parse(value) or (0, 0, 0, 1.0)
        chan = [(c / 255) / 12.92 if c / 255 <= 0.03928 else (((c / 255) + 0.055) / 1.055) ** 2.4 for c in (r, g, bl)]
        return 0.2126 * chan[0] + 0.7152 * chan[1] + 0.0722 * chan[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def theme_from_text(text: str, *, theme_id: str, name: str) -> ThemeSpec | None:
    fields = harvest(text)
    syntax = [k for k in fields if k.startswith("t_")]
    if "bg" not in fields or "fg" not in fields or len(syntax) < _MIN_SYNTAX:
        return None
    # Texto quase da cor do fundo indica que a heurística errou o papel de alguma cor.
    if _contrast(fields["bg"], fields["fg"]) < 3.0:
        return None
    fields["editor_bg"] = fields["bg"]
    return assemble(theme_id, name, dict(fields))


def _files(bundle: Bundle) -> list[str]:
    out = []
    for rel in bundle.with_suffix(*_SUFFIXES):
        if Path(rel).name.lower() in ("package.json", "extension.toml", "license.txt", "readme.txt"):
            continue
        raw = bundle.read(rel)
        if raw and len(raw) <= _MAX_BYTES:
            out.append(rel)
        if len(out) >= _MAX_FILES:
            break
    return out


def _is_generic(root: Path) -> bool:
    bundle = Bundle(root)
    return any(theme_from_text(decode(bundle.read(r) or b""), theme_id="x", name="x") for r in _files(bundle))


def load_generic(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"generic.{slug(root.name)}", name=root.name, version="0", kind="generic", path=root)
    used: set[str] = set()
    for rel in _files(bundle):
        stem = Path(rel).stem
        spec = theme_from_text(decode(bundle.read(rel) or b""), theme_id=f"generic_{slug(stem)}", name=title_of(stem))
        if spec and spec.id not in used:
            used.add(spec.id)
            ext.themes.append(spec)
    if ext.themes:
        ext.warnings.append("formato desconhecido: as cores foram deduzidas pelos nomes ao lado de cada uma; confira o resultado")
    return ext


registry.register(Format(
    "generic", "Desconhecido (leitura heurística)", _is_generic, load_generic, priority=98,
    suffixes=tuple(_SUFFIXES), provides="esquemas de cores de editores desconhecidos",
))
