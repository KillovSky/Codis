"""Eclipse: temas do Eclipse Color Theme, templates de código e gramáticas TextMate (TM4E)."""

from __future__ import annotations

import re
from pathlib import Path

from .. import registry, textmate
from ..common import decode
from ..model import Extension, SnippetSpec, ThemeSpec
from ..registry import Format
from ..safexml import children, descendants, local, parse_xml
from ..sources import Bundle
from ..themes import assemble, slug
from . import _tm

_MAX_ITEMS = 400
_THEME_TAGS = {
    "t_comment": ("singleLineComment", "multiLineComment"),
    "t_keyword": ("keyword",),
    "t_string": ("string",),
    "t_number": ("number",),
    "t_class": ("class", "interface"),
    "t_type": ("class", "interface"),
    "t_func": ("methodDeclaration", "method"),
    "t_decorator": ("annotation",),
    "t_operator": ("operator",),
    "t_constant": ("constant", "staticFinalField"),
    "t_variable": ("localVariable", "field"),
    "t_attr": ("field",),
}
_UI_TAGS = {
    "fg": "foreground", "bg": "background", "editor_bg": "background", "sel_bg": "selectionBackground",
    "sel_fg": "selectionForeground", "gutter_fg": "lineNumber", "line_hl": "currentLine",
}
_CONTEXT_LANG = (
    ("javascript", "javascript"), ("java", "java"), ("python", "python"), ("pydev", "python"),
    ("php", "php"), ("html", "html"), ("css", "css"), ("xml", "xml"), ("sql", "sql"),
    ("cdt", "cpp"), ("c++", "cpp"), ("golang", "go"), ("rust", "rust"), ("ruby", "ruby"),
    ("shell", "shell"), ("typescript", "typescript"), ("json", "json"),
)


def _is_eclipse(root: Path) -> bool:
    bundle = Bundle(root, jars=True)
    head = (bundle.read("plugin.xml") or b"")[:2000]
    if b"<plugin" in head or b"<?eclipse" in head:
        return True
    for rel in bundle.glob("*.xml")[:12]:
        head = (bundle.read(rel) or b"")[:3000]
        if b"<colorTheme" in head or (b"<templates" in head and b"<template " in head):
            return True
    return False


def from_color_theme(raw: bytes, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    root = parse_xml(raw)
    if root is None or local(root.tag) != "colorTheme":
        return None
    colors = {local(el.tag): el.get("color") for el in root if el.get("color")}
    fields: dict[str, str | None] = {}
    for target, tag in _UI_TAGS.items():
        fields[target] = colors.get(tag)
    for target, tags in _THEME_TAGS.items():
        fields[target] = next((colors[t] for t in tags if t in colors), None)
    if not (fields["bg"] or fields["fg"]):
        return None
    return assemble(theme_id, root.get("name") or fallback, fields)


def convert_template(value: str) -> str:
    """``${nome}`` do Eclipse vira ``${n:nome}``; ``${cursor}`` vira ``$0`` e ``$$`` vira ``$``."""
    order: dict[str, int] = {}

    def replace(match: re.Match[str]) -> str:
        if match.group(0) == "$$":
            return "$"
        name = match.group(1).split(":")[0].strip()
        if name == "cursor":
            return "$0"
        if name in ("line_selection", "word_selection"):
            return ""
        if name not in order:
            order[name] = len(order) + 1
            return f"${{{order[name]}:{name}}}"
        return f"${order[name]}"

    return re.sub(r"\$\$|\$\{([^}]*)\}", replace, value)


def _context_lang(context: str) -> str | None:
    low = context.lower()
    return next((lang for key, lang in _CONTEXT_LANG if key in low), None)


def _template_snippets(root_el, default_context: str = "") -> list[SnippetSpec]:
    out: list[SnippetSpec] = []
    for tpl in descendants(root_el, "template"):
        name = tpl.get("name")
        body = (tpl.text or "").strip("\n")
        for pattern in children(tpl, "pattern"):
            body = (pattern.text or "").strip("\n")
        lang = _context_lang(tpl.get("context") or tpl.get("contextTypeId") or default_context)
        if name and body and lang and tpl.get("deleted") != "true":
            out.append(SnippetSpec(lang, name, convert_template(body), tpl.get("description") or name))
    return out


def _manifest(raw: bytes | None) -> dict[str, str]:
    if not raw:
        return {}
    text = decode(raw).replace("\r\n", "\n").replace("\n ", "")
    out: dict[str, str] = {}
    for line in text.split("\n"):
        key, sep, value = line.partition(":")
        if sep:
            out[key.strip()] = value.strip()
    return out


def load_eclipse(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root, jars=True)
    mf = _manifest(bundle.read("META-INF/MANIFEST.MF"))
    plugin = parse_xml(bundle.read("plugin.xml") or b"")
    sym = mf.get("Bundle-SymbolicName", "").split(";")[0]
    name = mf.get("Bundle-Name") if mf.get("Bundle-Name") and not mf["Bundle-Name"].startswith("%") else (sym or root.name)
    ext = Extension(
        id=f"eclipse.{slug(sym or root.name)}", name=name or root.name, version=mf.get("Bundle-Version", "0"),
        kind="eclipse", path=root, publisher=mf.get("Bundle-Vendor", "") if not mf.get("Bundle-Vendor", "").startswith("%") else "",
    )
    used: set[str] = set()
    for rel in bundle.glob("*.xml")[:_MAX_ITEMS]:
        raw = bundle.read(rel) or b""
        head = raw[:3000]
        if b"<colorTheme" in head:
            stem = Path(rel).stem
            spec = from_color_theme(raw, theme_id=f"eclipse_{slug(ext.name)}_{slug(stem)}", fallback=stem)
            if spec and spec.id not in used:
                used.add(spec.id)
                ext.themes.append(spec)
        elif b"<templates" in head:
            root_el = parse_xml(raw)
            if root_el is not None:
                ext.snippets.extend(_template_snippets(root_el))
    if plugin is not None:
        for el in descendants(plugin, "extension"):
            point = el.get("point") or ""
            if point.endswith("ui.editors.templates"):
                for inc in children(el, "include"):
                    ref = bundle.resolve(inc.get("file") or "")
                    inc_root = parse_xml(bundle.read(ref) or b"") if ref else None
                    if inc_root is not None:
                        ext.snippets.extend(_template_snippets(inc_root))
                ext.snippets.extend(_template_snippets(el, default_context=el.get("point") or ""))
        _tm4e(plugin, bundle, ext, known)
        points = {el.get("point", "") for el in descendants(plugin, "extension")}
        handled = ("ui.editors.templates", "tm4e.registry.grammars", "core.contenttype.contentTypes")
        if any(not p.endswith(handled) for p in points):
            ext.ignored.append("contribuições de interface e de código do plugin (OSGi/Java, não executadas)")
    if any(n.endswith(".class") for n in bundle.names()[:5000]) and not any("Java" in i for i in ext.ignored):
        ext.ignored.append("código Java do plugin (OSGi, não executado)")
    return ext


def _tm4e(plugin, bundle: Bundle, ext: Extension, known: set[str]) -> None:
    """Gramáticas registradas pelo TM4E e as extensões de arquivo dos tipos de conteúdo."""
    scope_exts: dict[str, list[str]] = {}
    type_exts: dict[str, list[str]] = {}
    for ct in descendants(plugin, "content-type"):
        raw = ct.get("file-extensions") or ""
        type_exts[ct.get("id") or ""] = [f".{e.strip().lstrip('.').lower()}" for e in raw.split(",") if e.strip()]
    for bind in descendants(plugin, "scopeNameContentTypeBinding"):
        scope_exts.setdefault(bind.get("scopeName") or "", []).extend(type_exts.get(bind.get("contentTypeId") or "", []))
    for el in descendants(plugin, "grammar"):
        rel = bundle.resolve(el.get("path") or "")
        raw = bundle.read(rel) if rel else None
        if not raw:
            continue
        scope = el.get("scopeName") or ""
        try:
            grammar = textmate.load_grammar(raw)
            grammar.setdefault("scopeName", scope)
            exts = scope_exts.get(scope) or None
            _tm.language_from_grammar(grammar, ext, known, fallback=Path(rel).name.split(".")[0], extensions=exts)
        except Exception as exc:
            ext.warnings.append(f"gramática ilegível: {Path(rel or '').name} ({type(exc).__name__})")


registry.register(Format(
    "eclipse", "Eclipse", _is_eclipse, load_eclipse, priority=31,
    suffixes=(),
    provides="temas do Eclipse Color Theme, templates e gramáticas TextMate",
))
