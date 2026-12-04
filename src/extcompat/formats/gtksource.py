"""GtkSourceView (gedit, Mousepad, GNOME Text Editor): esquemas de estilo e definições de linguagem."""

from __future__ import annotations

import re
from pathlib import Path

from .. import registry
from ..common import simple_tokens, title_of
from ..model import Extension, LanguageSpec, ThemeSpec
from ..registry import Format
from ..safexml import children, descendants, local, parse_xml_entities
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 300
_STYLES = {
    "t_keyword": ("def:keyword", "def:statement"), "t_string": ("def:string",), "t_comment": ("def:comment",),
    "t_number": ("def:number", "def:decimal", "def:floating-point", "def:base-n-integer"),
    "t_type": ("def:type",), "t_class": ("def:type",), "t_func": ("def:function",), "t_constant": ("def:constant",),
    "t_builtin": ("def:builtin",), "t_variable": ("def:identifier",), "t_decorator": ("def:preprocessor",),
    "t_escape": ("def:special-char",), "t_operator": ("def:operator",), "t_tag": ("def:statement",),
}


def _scheme_files(bundle: Bundle) -> list[str]:
    return [r for r in bundle.with_suffix(".xml")[:500] if b"<style-scheme" in (bundle.read(r) or b"")[:3000]]


def _lang_files(bundle: Bundle) -> list[str]:
    return [r for r in bundle.with_suffix(".lang")[:500] if b"<language" in (bundle.read(r) or b"")[:3000]]


def _is_gtk(root: Path) -> bool:
    bundle = Bundle(root)
    return bool(_scheme_files(bundle) or _lang_files(bundle))


def from_scheme(raw: bytes, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    root = parse_xml_entities(raw)
    if root is None or local(root.tag) != "style-scheme":
        return None
    palette = {c.get("name"): c.get("value") for c in children(root, "color")}
    styles = {s.get("name"): s for s in children(root, "style")}

    def resolve(value: str | None) -> str | None:
        return palette.get(value, value) if value else None

    def attr(name: str, key: str, depth: int = 0) -> str | None:
        style = styles.get(name)
        if style is None or depth > 5:
            return None
        found = resolve(style.get(key))
        if found:
            return found
        ref = style.get("use-style")
        return attr(ref, key, depth + 1) if ref else None

    fields: dict[str, str | None] = {
        "fg": attr("text", "foreground"), "bg": attr("text", "background"), "editor_bg": attr("text", "background"),
        "sel_bg": attr("selection", "background"), "sel_fg": attr("selection", "foreground"),
        "cursor": attr("cursor", "foreground"), "line_hl": attr("current-line", "background"),
        "gutter_fg": attr("line-numbers", "foreground"), "sidebar_bg": attr("line-numbers", "background"),
    }
    for target, names in _STYLES.items():
        fields[target] = next((c for c in (attr(n, "foreground") for n in names) if c), None)
    if not (fields["bg"] and fields["fg"]):
        return None
    return assemble(theme_id, root.get("_name") or root.get("name") or fallback, fields)


def language_from_lang(raw: bytes, known: set[str]) -> LanguageSpec | None:
    root = parse_xml_entities(raw)
    if root is None or local(root.tag) != "language":
        return None
    lid = slug(root.get("id") or root.get("name") or "").replace("_", "-")
    props = {p.get("name"): (p.text or "").strip() for p in descendants(root, "property")}
    exts = [f".{g.lstrip('*.').lower()}" for g in re.split(r"[;\s]+", props.get("globs", "")) if g.startswith("*.")]
    if not lid or lid in known or not exts:
        return None
    line = props.get("line-comment-start") or None
    start, end = props.get("block-comment-start"), props.get("block-comment-end")
    block = (start, end) if start and end else None
    buckets: dict[str, list[str]] = {"kw": [], "type": [], "const": [], "builtin": []}
    for ctx in descendants(root, "context"):
        style = (ctx.get("style-ref") or "").lower()
        key = "type" if "type" in style else "const" if re.search(r"bool|const|null|special", style) else \
            "builtin" if re.search(r"builtin|function|support", style) else "kw" if re.search(r"keyword|statement|reserved", style) else ""
        if key:
            buckets[key].extend(k.text.strip() for k in children(ctx, "keyword") if k.text and re.fullmatch(r"[A-Za-z_]\w*", k.text.strip()))
    tokens, kws = simple_tokens(line_comment=line, block_comment=block, keywords=buckets["kw"], constants=buckets["const"],
                                builtins=buckets["builtin"], types=buckets["type"])
    return LanguageSpec(id=lid, label=root.get("_name") or root.get("name") or title_of(lid), extensions=exts,
                        comment=line, comment_block=block, patterns=tokens, keywords=kws)


def load_gtk(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    ext = Extension(id=f"gtksourceview.{slug(root.name)}", name=root.name, version="0", kind="gtksourceview", path=root)
    for rel in _scheme_files(bundle):
        stem = Path(rel).stem
        spec = from_scheme(bundle.read(rel) or b"", theme_id=f"gtk_{slug(stem)}", fallback=title_of(stem))
        if spec:
            ext.themes.append(spec)
        else:
            ext.warnings.append(f"{Path(rel).name}: esquema sem cor de texto e de fundo")
    for rel in _lang_files(bundle):
        lang = language_from_lang(bundle.read(rel) or b"", known)
        if lang and not any(x.id == lang.id for x in ext.languages):
            ext.languages.append(lang)
    return ext


registry.register(Format(
    "gtksourceview", "GtkSourceView (gedit, Mousepad)", _is_gtk, load_gtk, priority=63, suffixes=(".lang",),
    provides="esquemas de estilo e linguagens",
))
