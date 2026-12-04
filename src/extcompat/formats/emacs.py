"""Emacs: temas (``deftheme``), snippets do yasnippet e modos simples. O Elisp só é lido, nunca avaliado."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .. import colors as col
from .. import registry, sexp
from ..common import decode, mode_lang, simple_tokens, title_of
from ..model import Extension, LanguageSpec, SnippetSpec, ThemeSpec
from ..registry import Format
from ..sexp import Sym, head, unquote
from ..sources import Bundle
from ..themes import assemble, slug

_MAX_FILES = 600
_YAS_HEADER = re.compile(r"^#\s*([\w-]+)\s*:\s*(.*)$")
_GRAY = re.compile(r"^gr[ae]y(\d{1,3})$")

# Face do Emacs -> (campo do Codis, atributo).
_FACES: dict[str, tuple[str, str]] = {
    "font-lock-keyword-face": ("t_keyword", ":foreground"),
    "font-lock-string-face": ("t_string", ":foreground"),
    "font-lock-comment-face": ("t_comment", ":foreground"),
    "font-lock-function-name-face": ("t_func", ":foreground"),
    "font-lock-type-face": ("t_type", ":foreground"),
    "font-lock-constant-face": ("t_constant", ":foreground"),
    "font-lock-builtin-face": ("t_builtin", ":foreground"),
    "font-lock-variable-name-face": ("t_variable", ":foreground"),
    "font-lock-preprocessor-face": ("t_decorator", ":foreground"),
    "font-lock-number-face": ("t_number", ":foreground"),
    "font-lock-operator-face": ("t_operator", ":foreground"),
    "font-lock-regexp-grouping-construct": ("t_regex", ":foreground"),
    "font-lock-escape-face": ("t_escape", ":foreground"),
    "font-lock-property-name-face": ("t_attr", ":foreground"),
    "link": ("t_link", ":foreground"),
    "region": ("sel_bg", ":background"),
    "cursor": ("cursor", ":background"),
    "hl-line": ("line_hl", ":background"),
    "line-number": ("gutter_fg", ":foreground"),
    "line-number-current-line": ("gutter_active_fg", ":foreground"),
    "mode-line": ("statusbar_bg", ":background"),
    "minibuffer-prompt": ("accent", ":foreground"),
    "error": ("err_fg", ":foreground"),
    "warning": ("warn_fg", ":foreground"),
    "success": ("ok_fg", ":foreground"),
    "shadow": ("fg_muted", ":foreground"),
    "vertical-border": ("border", ":foreground"),
}


def _is_emacs(root: Path) -> bool:
    bundle = Bundle(root)
    if any(n.lower().endswith(".el") for n in bundle.names()):
        return True
    return any(n.lower().startswith("snippets/") and n.lower().endswith(".yasnippet") for n in bundle.names())


# --- cores e faces ----------------------------------------------------------------------


def _named_color(name: str) -> str | None:
    gray = _GRAY.match(name.lower())
    if gray:
        level = round(int(gray.group(1)) * 2.55)
        return col.to_hex(level, level, level)
    return col.normalize(name.replace(" ", ""))


def _bindings(forms: list[Any]) -> dict[str, Any]:
    """Valores literais de ``let``, ``defvar``, ``defconst`` e ``setq``: strings e listas simples."""
    env: dict[str, Any] = {}

    def literal(node: Any) -> Any:
        node = unquote(node)
        return node if isinstance(node, (str, list)) and not isinstance(node, Sym) else None

    for node in (n for form in forms for n in sexp.walk(form)):
        h = head(node)
        if h in ("let", "let*") and len(node) > 1 and isinstance(node[1], list):
            for pair in node[1]:
                if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], Sym) and literal(pair[1]) is not None:
                    env[str(pair[0])] = literal(pair[1])
        elif h in ("defvar", "defconst", "defcustom") and len(node) > 2 and isinstance(node[1], Sym):
            if literal(node[2]) is not None:
                env[str(node[1])] = literal(node[2])
        elif h == "setq":
            for key, value in zip(node[1::2], node[2::2], strict=False):
                if isinstance(key, Sym) and literal(value) is not None:
                    env[str(key)] = literal(value)
    return env


def _value(node: Any, env: dict[str, Any]) -> Any:
    if isinstance(node, list) and len(node) == 2 and node[0] in (sexp.COMMA, sexp.COMMA_AT):
        node = node[1]
        return env.get(str(node)) if isinstance(node, Sym) else None
    if isinstance(node, Sym):
        return env.get(str(node), str(node))
    return node


def _display_ok(display: Any, dark: bool, env: dict[str, Any]) -> bool:
    """Se a condição de exibição de um rosto vale para uma tela gráfica colorida do fundo dado."""
    if isinstance(display, list) and head(display) == ",":
        display = _value(display, env)
    if not isinstance(display, list):
        return True  # ``t`` ou uma variável que não conseguimos resolver
    if display and isinstance(display[0], list) and display[0] and isinstance(display[0][0], list):
        return any(_display_ok(alt, dark, env) for alt in display)
    for cond in display:
        if not (isinstance(cond, list) and cond and isinstance(cond[0], Sym)):
            continue
        key, values = str(cond[0]), {str(v) for v in cond[1:]}
        if key == "class" and "color" not in values:
            return False
        if key == "background" and ("dark" if dark else "light") not in values:
            return False
        if key == "type" and values <= {"tty"}:
            return False
    return True


def _face_attrs(spec_list: Any, dark: bool, env: dict[str, Any]) -> dict[str, Any]:
    """Atributos da primeira especificação do rosto que vale para o fundo escuro ou claro."""
    specs = spec_list if isinstance(spec_list, list) else []
    for spec in specs:
        if not isinstance(spec, list) or len(spec) < 2:
            continue
        if not _display_ok(spec[0], dark, env):
            continue
        attrs = spec[1] if isinstance(spec[1], list) else spec[1:]
        pl = sexp.plist([_value(a, env) if not isinstance(a, Sym) else a for a in attrs])
        if pl:
            return pl
    return {}


def _color_of(value: Any) -> str | None:
    if isinstance(value, str):
        return _named_color(value)
    return None


def from_emacs_theme(text: str, *, theme_id: str, fallback: str) -> ThemeSpec | None:
    forms = sexp.parse_all(text)
    env = _bindings(forms)
    name = fallback
    for node in forms:
        if head(node) == "deftheme" and len(node) > 1:
            name = str(node[1])
    faces: dict[str, Any] = {}
    for node in (n for form in forms for n in sexp.walk(form)):
        if head(node) != "custom-theme-set-faces":
            continue
        for entry in node[2:]:
            entry = unquote(entry)
            if not (isinstance(entry, list) and entry):
                continue
            # Uma definição ``(rosto especificações)``, ou uma lista delas quando vem toda entre aspas.
            for item in [entry] if isinstance(entry[0], Sym) else entry:
                if isinstance(item, list) and len(item) >= 2 and isinstance(item[0], Sym):
                    faces[str(item[0])] = item[1]
    if not faces:
        return None
    dark_hint = None
    if "frame-background-mode" in {str(k) for k in env} or any(
        head(n) == "setq" and "frame-background-mode" in [str(x) for x in n] for form in forms for n in sexp.walk(form)
    ):
        dark_hint = "dark" in text.split("frame-background-mode", 1)[1][:30]
    default_bg = _color_of(_face_attrs(faces.get("default"), True, env).get(":background")) or _color_of(
        _face_attrs(faces.get("default"), False, env).get(":background")
    )
    dark = dark_hint if dark_hint is not None else (col.is_dark(default_bg) if default_bg else "light" not in name.lower())

    def attrs_of(face: str, depth: int = 0) -> dict[str, Any]:
        attrs = _face_attrs(faces.get(face), dark, env)
        parent = attrs.get(":inherit")
        if depth < 4 and isinstance(parent, str) and parent != face and (":foreground" not in attrs or ":background" not in attrs):
            return {**attrs_of(parent, depth + 1), **attrs}
        return attrs

    fields: dict[str, str | None] = {}
    base = attrs_of("default")
    fields["fg"], fields["bg"], fields["editor_bg"] = (
        _color_of(base.get(":foreground")), _color_of(base.get(":background")), _color_of(base.get(":background")),
    )
    for face, (target, attr) in _FACES.items():
        if face in faces:
            fields[target] = _color_of(attrs_of(face).get(attr))
    if face_fg := attrs_of("mode-line").get(":foreground"):
        fields["statusbar_fg"] = _color_of(face_fg)
    if not (fields["bg"] or fields["fg"]):
        return None
    return assemble(theme_id, title_of(name), fields, dark)


# --- snippets do yasnippet ----------------------------------------------------------------


def _convert_yas_body(body: str) -> str | None:
    """Corpo do yasnippet em sintaxe TextMate; ``None`` se depender de Elisp que não executamos."""
    if re.search(r"`[^`]*`", body):
        body = re.sub(r"`[^`]*`", "", body)  # expressões Elisp entre crases são descartadas
    body = re.sub(r"\$\{(\d+):\$\(.*?\)\}", r"$\1", body, flags=re.DOTALL)
    if "$(" in body:
        return None
    return body


def parse_yasnippet(text: str, lang: str, key_default: str) -> SnippetSpec | None:
    lines = text.replace("\r\n", "\n").split("\n")
    meta: dict[str, str] = {}
    body_start = 0
    if any(line.strip() == "# --" for line in lines):
        for i, line in enumerate(lines):
            if line.strip() == "# --":
                body_start = i + 1
                break
            m = _YAS_HEADER.match(line)
            if m:
                meta[m.group(1).lower()] = m.group(2).strip()
    body = "\n".join(lines[body_start:]).rstrip("\n")
    converted = _convert_yas_body(body)
    key = meta.get("key") or key_default
    if not (converted and key):
        return None
    return SnippetSpec(lang, key, converted, meta.get("name") or key)


def _define_snippets(forms: list[Any]) -> list[SnippetSpec]:
    out: list[SnippetSpec] = []
    for node in (n for form in forms for n in sexp.walk(form)):
        if head(node) != "yas-define-snippets" or len(node) < 3:
            continue
        mode = unquote(node[1])
        entries = unquote(node[2])
        if not isinstance(mode, Sym) or not isinstance(entries, list):
            continue
        lang = mode_lang(str(mode))
        for entry in entries:
            if isinstance(entry, list) and len(entry) >= 2 and isinstance(entry[0], str) and isinstance(entry[1], str):
                body = _convert_yas_body(entry[1])
                if body:
                    out.append(SnippetSpec(lang, entry[0], body, str(entry[2]) if len(entry) > 2 and isinstance(entry[2], str) else entry[0]))
    return out


# --- modos --------------------------------------------------------------------------------

_AUTO_MODE = re.compile(r"^\\\.([\w+-]+)\\'$")
_AUTO_MODE_GROUP = re.compile(r"^\\\.\\\(([\w+|\\-]+)\\\)\\'$")


def _extensions_of(pattern: str) -> list[str]:
    m = _AUTO_MODE.match(pattern)
    if m:
        return [f".{m.group(1).lower()}"]
    m = _AUTO_MODE_GROUP.match(pattern)
    if m:
        return [f".{e.lower()}" for e in m.group(1).replace("\\|", "|").split("|") if e]
    return []


def _modes(forms: list[Any], known: set[str]) -> list[LanguageSpec]:
    """Modos principais que registram extensões em ``auto-mode-alist`` e listam palavras-chave."""
    exts_by_mode: dict[str, list[str]] = {}
    for node in (n for form in forms for n in sexp.walk(form)):
        h = head(node)
        candidates: list[Any] = []
        if h == "add-to-list" and len(node) >= 3 and unquote(node[1]) == Sym("auto-mode-alist"):
            candidates = [unquote(node[2])]
        elif h == "setq" and len(node) >= 3 and node[1] == Sym("auto-mode-alist"):
            candidates = [c for c in sexp.walk(node) if isinstance(c, list) and len(c) == 3 and c[1] == Sym(".")]
        for cand in candidates:
            if isinstance(cand, list) and head(cand) == "cons" and len(cand) == 3:
                cand = [cand[1], Sym("."), unquote(cand[2])]
            if isinstance(cand, list) and len(cand) == 3 and isinstance(cand[0], str) and isinstance(cand[2], Sym):
                exts = _extensions_of(cand[0])
                if exts:
                    exts_by_mode.setdefault(str(cand[2]), []).extend(exts)
    words: list[str] = []
    for node in (n for form in forms for n in sexp.walk(form)):
        if head(node) in ("defconst", "defvar", "defcustom") and len(node) > 2 and isinstance(node[1], Sym) and "keywords" in node[1]:
            lst = unquote(node[2])
            if isinstance(lst, list):
                words.extend(w for w in lst if isinstance(w, str))
    comment = None
    for node in (n for form in forms for n in sexp.walk(form)):
        if head(node) in ("setq", "setq-local") and len(node) >= 3 and node[1] == Sym("comment-start") and isinstance(node[2], str):
            comment = node[2].strip()
    out: list[LanguageSpec] = []
    for mode, exts in exts_by_mode.items():
        lid = mode_lang(mode)
        if lid in known:
            continue
        tokens, kw = simple_tokens(line_comment=comment, keywords=words)
        out.append(LanguageSpec(id=lid, label=title_of(lid), extensions=sorted(set(exts)), comment=comment, patterns=tokens, keywords=kw))
    return out


def load_emacs(root: Path, known: set[str]) -> Extension:
    bundle = Bundle(root)
    pkg_name, pkg_version, pkg_desc = root.name, "0", ""
    for rel in bundle.glob("*-pkg.el")[:1]:
        for node in sexp.parse_all(bundle.text(rel) or ""):
            if head(node) == "define-package" and len(node) > 2:
                pkg_name, pkg_version = str(node[1]), str(node[2])
                pkg_desc = str(node[3]) if len(node) > 3 and isinstance(node[3], str) else ""
    ext = Extension(
        id=f"emacs.{slug(pkg_name)}", name=pkg_name, version=pkg_version, kind="emacs", path=root, description=pkg_desc
    )
    code_files = 0
    all_forms: list[Any] = []
    for rel in bundle.with_suffix(".el")[:_MAX_FILES]:
        text = bundle.text(rel)
        if text is None:
            continue
        stem = Path(rel).name[:-3]
        if rel.endswith("-pkg.el"):
            continue
        try:
            forms = sexp.parse_all(text)
        except ValueError as exc:
            ext.warnings.append(f"{Path(rel).name}: não foi possível ler ({exc})")
            continue
        code_files += 1
        if any(head(f) == "deftheme" for f in forms):
            theme_id = f"emacs_{slug(stem.removesuffix('-theme'))}"
            spec = from_emacs_theme(text, theme_id=theme_id, fallback=stem.removesuffix("-theme"))
            if spec:
                ext.themes.append(spec)
            else:
                ext.warnings.append(f"{Path(rel).name}: tema montado por macros ou paletas; nenhuma cor literal encontrada")
        else:
            ext.snippets.extend(_define_snippets(forms))
            all_forms.extend(forms)
    ext.languages.extend(_modes(all_forms, known))

    for rel in bundle.names():
        parts = rel.split("/")
        if len(parts) >= 3 and parts[0] == "snippets" and not parts[-1].startswith(".") and not parts[-1].endswith((".el", "~")):
            raw = bundle.read(rel)
            if raw:
                spec = parse_yasnippet(decode(raw), mode_lang(parts[1]), parts[-1].split(".")[0])
                if spec:
                    ext.snippets.append(spec)
    if code_files and not ext.themes and not ext.languages:
        ext.ignored.append("código Elisp do pacote (não é executado)")
    elif code_files:
        ext.ignored.append("o restante do código Elisp (não é executado)")
    return ext


registry.register(Format(
    "emacs", "Emacs", _is_emacs, load_emacs, priority=41,
    suffixes=(".el", ".tar"),
    provides="temas, snippets do yasnippet e modos simples",
))
