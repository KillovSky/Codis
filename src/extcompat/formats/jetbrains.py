"""JetBrains (IntelliJ IDEA, PyCharm, WebStorm, CLion, Rider...): esquemas de cores, temas, live templates e tipos de arquivo."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - só tipos; a leitura passa por safexml
from pathlib import Path

from .. import registry, textmate
from ..common import decode
from ..jsonc import as_dict, loads_jsonc
from ..model import Extension, LanguageSpec, SnippetSpec, ThemeSpec
from ..registry import Format
from ..safexml import children, descendants, local, parse_xml
from ..sources import Bundle
from ..themes import assemble, slug
from . import _tm

_MAX_ITEMS = 400

# Atributos do esquema (``.icls``) e o campo do Codis que cada um alimenta.
_ATTRIBUTES = {
    "t_keyword": ("DEFAULT_KEYWORD",),
    "t_string": ("DEFAULT_STRING",),
    "t_comment": ("DEFAULT_LINE_COMMENT", "DEFAULT_BLOCK_COMMENT", "DEFAULT_DOC_COMMENT"),
    "t_number": ("DEFAULT_NUMBER",),
    "t_func": ("DEFAULT_FUNCTION_DECLARATION", "DEFAULT_INSTANCE_METHOD", "DEFAULT_STATIC_METHOD"),
    "t_type": ("DEFAULT_CLASS_NAME", "DEFAULT_CLASS_REFERENCE", "DEFAULT_INTERFACE_NAME"),
    "t_class": ("DEFAULT_CLASS_NAME",),
    "t_operator": ("DEFAULT_OPERATION_SIGN",),
    "t_decorator": ("DEFAULT_METADATA",),
    "t_variable": ("DEFAULT_LOCAL_VARIABLE", "DEFAULT_IDENTIFIER"),
    "t_constant": ("DEFAULT_CONSTANT",),
    "t_builtin": ("DEFAULT_PREDEFINED_SYMBOL",),
    "t_tag": ("DEFAULT_TAG",),
    "t_attr": ("DEFAULT_ATTRIBUTE",),
    "t_escape": ("DEFAULT_VALID_STRING_ESCAPE",),
    "t_link": ("HYPERLINK_ATTRIBUTES",),
    "t_invalid": ("DEFAULT_INVALID_STRING_ESCAPE",),
}
_COLORS = {
    "cursor": ("CARET_COLOR",),
    "line_hl": ("CARET_ROW_COLOR",),
    "sel_bg": ("SELECTION_BACKGROUND",),
    "sel_fg": ("SELECTION_FOREGROUND",),
    "gutter_fg": ("LINE_NUMBERS_COLOR",),
    "gutter_active_fg": ("LINE_NUMBER_ON_CARET_ROW_COLOR",),
}

# Contextos de live template do JetBrains que viram linguagem do Codis.
_CONTEXT_LANG = (
    ("JAVA_SCRIPT", "javascript"), ("JS_", "javascript"), ("TYPESCRIPT", "typescript"),
    ("JAVA", "java"), ("KOTLIN", "kotlin"), ("PYTHON", "python"), ("HTML", "html"),
    ("CSS", "css"), ("SCSS", "scss"), ("XML", "xml"), ("JSON", "json"), ("SQL", "sql"),
    ("GO", "go"), ("RUST", "rust"), ("PHP", "php"), ("RUBY", "ruby"), ("SHELL", "shell"),
    ("MARKDOWN", "markdown"), ("YAML", "yaml"), ("C_", "c"), ("CPP", "cpp"), ("OC", "c"),
    ("CSHARP", "csharp"), ("SWIFT", "swift"), ("DART", "dart"), ("LUA", "lua"),
)
_GROUP_LANG = {
    "java": "java", "kotlin": "kotlin", "python": "python", "javascript": "javascript",
    "typescript": "typescript", "html": "html", "css": "css", "xml": "xml", "sql": "sql",
    "go": "go", "rust": "rust", "php": "php", "ruby": "ruby", "shell": "shell", "c++": "cpp",
    "c#": "csharp", "swift": "swift", "markdown": "markdown", "json": "json", "yaml": "yaml",
}


def _is_jetbrains(root: Path) -> bool:
    bundle = Bundle(root, jars=True)
    if bundle.has("META-INF/plugin.xml") or bundle.with_suffix(".icls", ".theme.json"):
        return True
    for rel in bundle.glob("templates/*.xml", "*livetemplates*.xml", "*.xml")[:12]:
        raw = bundle.read(rel)
        if raw and b"<templateSet" in raw[:4000]:
            return True
    return False


# --- esquemas de cores -----------------------------------------------------------------


def _option_value(el: ET.Element, key: str) -> str | None:
    for opt in children(el, "option"):
        if opt.get("name") == key and opt.get("value"):
            return opt.get("value")
    return None


def _hex(value: str | None) -> str | None:
    """O JetBrains grava hex sem ``#`` (``2b2b2b``); aceita também 8 dígitos com alfa à esquerda."""
    if not value:
        return None
    value = value.strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}", value):
        return f"#{value}"
    if re.fullmatch(r"[0-9a-fA-F]{8}", value):
        return f"#{value[2:]}"
    return None


def from_icls(raw: bytes, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    root = parse_xml(raw)
    if root is None or local(root.tag) != "scheme":
        return None
    name = root.get("name") or fallback
    attrs: dict[str, dict[str, str]] = {}
    for block in children(root, "attributes"):
        for opt in children(block, "option"):
            holder = next(iter(children(opt, "value")), None)
            key = opt.get("name")
            if holder is None or not key:
                continue
            entry = {}
            for field, option in (("fg", "FOREGROUND"), ("bg", "BACKGROUND")):
                color = _hex(_option_value(holder, option))
                if color:
                    entry[field] = color
            if entry:
                attrs[key] = entry
    ui: dict[str, str] = {}
    for block in children(root, "colors"):
        for opt in children(block, "option"):
            if opt.get("name") and _hex(opt.get("value")):
                ui[opt.get("name", "")] = _hex(opt.get("value")) or ""
    fields: dict[str, str | None] = {}
    text = attrs.get("TEXT", {})
    fields["fg"], fields["bg"], fields["editor_bg"] = text.get("fg"), text.get("bg"), text.get("bg")
    for target, keys in _COLORS.items():
        fields[target] = next((ui[k] for k in keys if k in ui), None)
    for target, keys in _ATTRIBUTES.items():
        fields[target] = next((attrs[k]["fg"] for k in keys if k in attrs and "fg" in attrs[k]), None)
    fields["gutter_fg"] = fields["gutter_fg"] or None
    if "GUTTER_BACKGROUND" in ui:
        fields["sidebar_bg"] = ui["GUTTER_BACKGROUND"]
    parent = (root.get("parent_scheme") or "").lower()
    dark = {"darcula": True, "default": False}.get(parent)
    if fields["bg"]:
        dark = None  # o fundo decide
    if not (fields["bg"] or fields["fg"]):
        return None
    return assemble(theme_id, name, fields, dark)


def _theme_ui_colors(doc: dict[str, object]) -> dict[str, str | None]:
    """Cores de interface de um ``.theme.json``: tabela ``colors`` e bloco ``ui``."""
    named = {str(k): str(v) for k, v in as_dict(doc.get("colors")).items()}
    ui = as_dict(doc.get("ui"))

    def lookup(group: str, key: str) -> str | None:
        value = as_dict(ui.get(group)).get(key)
        if not isinstance(value, str):
            return None
        return _hex(named.get(value, value)) or (named.get(value) if value in named else None) or (
            value if value.startswith("#") else None
        )

    return {
        "fg": lookup("*", "foreground"),
        "sidebar_bg": lookup("Tree", "background") or lookup("*", "background"),
        "panel_bg": lookup("*", "background"),
        "sel_bg": lookup("*", "selectionBackground") or lookup("Tree", "selectionBackground"),
        "sel_fg": lookup("*", "selectionForeground"),
        "border": lookup("*", "borderColor"),
        "accent": lookup("*", "accentColor") or lookup("Component", "focusColor"),
        "btn_bg": lookup("Button", "background"),
        "btn_fg": lookup("Button", "foreground"),
        "btn_primary": lookup("Button", "default.startBackground") or lookup("Button", "default.background"),
        "tabbar_bg": lookup("EditorTabs", "background"),
        "tab_act_bg": lookup("EditorTabs", "underlinedTabBackground"),
        "statusbar_bg": lookup("StatusBar", "background"),
    }


# --- live templates ----------------------------------------------------------------------


def _template_lang(contexts: list[str], group: str) -> str | None:
    for name in contexts:
        upper = name.upper()
        for prefix, lang in _CONTEXT_LANG:
            if upper.startswith(prefix):
                return lang
    return _GROUP_LANG.get(group.strip().lower())


def convert_template(value: str, variables: dict[str, str]) -> str:
    """``$VAR$`` do JetBrains vira ``${n:padrão}``; ``$END$`` vira ``$0`` e ``$SELECTION$`` some."""
    order: dict[str, int] = {}

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name == "":
            return "$"
        if name == "END":
            return "$0"
        if name in ("SELECTION", "SELECTED"):
            return ""
        if name not in order:
            order[name] = len(order) + 1
            default = variables.get(name, "")
            return f"${{{order[name]}:{default or name.lower()}}}"
        return f"${order[name]}"

    return re.sub(r"\$([A-Za-z_]\w*|)\$", replace, value)


def templates_from_xml(raw: bytes) -> list[SnippetSpec]:
    root = parse_xml(raw)
    if root is None or local(root.tag) != "templateSet":
        return []
    group = root.get("group") or ""
    out: list[SnippetSpec] = []
    for tpl in children(root, "template"):
        name, value = tpl.get("name"), tpl.get("value")
        if not name or not value:
            continue
        variables = {}
        for var in children(tpl, "variable"):
            default = (var.get("defaultValue") or "").strip().strip('"').strip("&quot;")
            if var.get("name") and default and not default.startswith(("complete", "className", "suggest")):
                variables[var.get("name", "")] = default
        contexts = [o.get("name", "") for ctx in children(tpl, "context") for o in children(ctx, "option") if o.get("value") == "true"]
        lang = _template_lang(contexts, group)
        if lang:
            out.append(SnippetSpec(lang, name, convert_template(value, variables), tpl.get("description") or name))
    return out


# --- plugin.xml e leitura geral ------------------------------------------------------------


def _strip_html(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def load_jetbrains(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root, jars=True)
    meta: dict[str, str] = {}
    plugin = parse_xml(bundle.read("META-INF/plugin.xml") or b"")
    if plugin is not None:
        for tag in ("name", "id", "version", "vendor", "description"):
            el = next(iter(descendants(plugin, tag)), None)
            if el is not None and (el.text or "").strip():
                meta[tag] = (el.text or "").strip()
    name = meta.get("name") or root.name
    ext = Extension(
        id=f"jetbrains.{slug(meta.get('id') or root.name)}", name=name, version=meta.get("version", "0"),
        kind="jetbrains", path=root, publisher=meta.get("vendor", ""),
        description=_strip_html(meta.get("description", ""))[:400],
    )

    # Esquemas de cores (.icls e .xml referenciados pelo plugin) e temas de interface (.theme.json).
    scheme_files = set(bundle.with_suffix(".icls"))
    theme_docs: list[tuple[str, dict[str, object]]] = []
    if plugin is not None:
        for el in descendants(plugin, "bundledColorScheme"):
            ref = bundle.resolve(el.get("path") or "", ".icls", ".xml")
            if ref:
                scheme_files.add(ref)
    for rel in bundle.with_suffix(".theme.json")[:_MAX_ITEMS]:
        try:
            doc = loads_jsonc(decode(bundle.read(rel) or b""))
        except (ValueError, RecursionError):
            ext.warnings.append(f"tema ilegível: {Path(rel).name}")
            continue
        if isinstance(doc, dict):
            theme_docs.append((rel, doc))

    used: set[str] = set()
    consumed: set[str] = set()
    for rel, doc in theme_docs:
        label = str(doc.get("name") or Path(rel).name.split(".")[0])
        scheme_ref = doc.get("editorScheme")
        scheme_rel = bundle.resolve(scheme_ref, ".xml", ".icls") if isinstance(scheme_ref, str) else None
        spec = None
        if scheme_rel:
            spec = from_icls(bundle.read(scheme_rel) or b"", theme_id=f"jb_{slug(name)}_{slug(label)}", fallback=label)
            consumed.add(scheme_rel)
        ui = _theme_ui_colors(doc)
        dark = bool(doc.get("dark", True))
        if spec is not None:
            merged = {**{k: v for k, v in ui.items() if v}, **spec.fields}
            spec = assemble(spec.id, label, merged, dark if not spec.fields.get("bg") else None)
        else:
            spec = assemble(f"jb_{slug(name)}_{slug(label)}", label, dict(ui), dark)
        if spec.id not in used:
            used.add(spec.id)
            ext.themes.append(spec)
    for rel in sorted(scheme_files - consumed)[:_MAX_ITEMS]:
        stem = Path(rel).stem
        theme_id = f"jb_{slug(name)}_{slug(stem)}"
        spec = from_icls(bundle.read(rel) or b"", theme_id=theme_id, fallback=stem)
        if spec is None:
            if rel.lower().endswith(".icls"):
                ext.warnings.append(f"esquema ilegível: {Path(rel).name}")
            continue
        if spec.id not in used:
            used.add(spec.id)
            ext.themes.append(spec)

    # Live templates.
    template_files = set(bundle.glob("templates/*.xml", "*livetemplates/*.xml", "*/templates/*.xml"))
    if plugin is not None:
        for el in descendants(plugin, "defaultLiveTemplates"):
            ref = bundle.resolve(el.get("file") or "", ".xml")
            if ref:
                template_files.add(ref)
    for rel in sorted(template_files)[:_MAX_ITEMS]:
        ext.snippets.extend(templates_from_xml(bundle.read(rel) or b""))

    # Tipos de arquivo declarados e gramáticas TextMate embutidas.
    prefs = _tm.preferences_comments([r for r in (bundle.read(p) for p in bundle.with_suffix(".tmpreferences")) if r])
    for rel in bundle.with_suffix(".tmlanguage", ".tmlanguage.json")[:60]:
        raw = bundle.read(rel)
        if raw:
            try:
                _tm.language_from_grammar(
                    textmate.load_grammar(raw), ext, known, fallback=Path(rel).name.split(".")[0], comments=prefs
                )
            except Exception as exc:
                ext.warnings.append(f"gramática ilegível: {Path(rel).name} ({type(exc).__name__})")
    if plugin is not None:
        for el in descendants(plugin, "fileType"):
            exts = [f".{e.strip().lstrip('.').lower()}" for e in (el.get("extensions") or "").split(";") if e.strip()]
            lid = slug(el.get("name") or "").replace("_", "-")
            if exts and lid and lid not in known and not any(lg.id == lid for lg in ext.languages):
                ext.languages.append(LanguageSpec(id=lid, label=el.get("name") or lid, extensions=exts))
        tags = {local(el.tag) for ex in descendants(plugin, "extensions") for el in ex}
        code_tags = tags - {"bundledColorScheme", "themeProvider", "defaultLiveTemplates", "fileType", "bundledTextMateBundle"}
        if code_tags:
            ext.ignored.append("ações, serviços e janelas do plugin (código Java/Kotlin, exige a JVM do IDE)")
    has_class = any(n.endswith(".class") for n in bundle.names()[:5000])
    if has_class and not any("Java/Kotlin" in i for i in ext.ignored):
        ext.ignored.append("código Java/Kotlin do plugin (exige a JVM do IDE)")
    if bundle.with_suffix(".keymap", "keymap.xml"):
        ext.ignored.append("mapas de atalhos")
    return ext


registry.register(Format(
    "jetbrains", "JetBrains (IntelliJ, PyCharm...)", _is_jetbrains, load_jetbrains, priority=30,
    suffixes=(".icls", ".theme.json", ".jar"),
    provides="esquemas de cores, temas, live templates e tipos de arquivo",
))
