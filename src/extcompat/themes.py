"""Tradução de temas de cores do VS Code, do Zed e do Vim/Neovim para o ``Theme`` do Codis."""

from __future__ import annotations

import re
from typing import Any

from . import colors as col
from .jsonc import as_dict
from .model import ThemeSpec

# Campos de sintaxe do Theme e os escopos TextMate (prefixos) que os alimentam, do mais
# geral para o mais específico. O escopo mais específico presente no tema vence.
_SYNTAX_SCOPES: dict[str, tuple[str, ...]] = {
    "t_comment": ("comment",),
    "t_string": ("string",),
    "t_number": ("constant.numeric",),
    "t_keyword": ("keyword", "storage", "keyword.control"),
    "t_operator": ("keyword.operator",),
    "t_func": ("entity.name.function", "support.function", "meta.function-call"),
    "t_type": ("entity.name.type", "support.type", "storage.type"),
    "t_class": ("entity.name.class", "entity.name.type.class"),
    "t_variable": ("variable",),
    "t_decorator": ("meta.decorator", "entity.name.function.decorator", "storage.type.annotation"),
    "t_constant": ("constant", "constant.language"),
    "t_builtin": ("support.function", "support.class", "support.constant"),
    "t_tag": ("entity.name.tag",),
    "t_attr": ("entity.other.attribute-name",),
    "t_heading": ("markup.heading", "entity.name.section"),
    "t_regex": ("string.regexp",),
    "t_escape": ("constant.character.escape",),
    "t_link": ("markup.underline.link",),
    "t_namespace": ("entity.name.namespace", "entity.name.module"),
    "t_invalid": ("invalid",),
}

_REQUIRED = (
    "bg", "fg", "fg_muted", "editor_bg", "cursor", "sidebar_bg", "activity_bg", "tabbar_bg",
    "tab_act_bg", "tab_act_fg", "tab_in_fg", "panel_bg", "floating_bg", "sel_bg", "sel_fg",
    "input_bg", "border", "btn_bg", "btn_hover", "btn_fg", "btn_primary", "btn_primary_fg",
    "scroll_bg", "scroll_thumb", "ok_fg", "warn_fg", "err_fg", "accent", "t_keyword",
    "t_string", "t_comment", "t_number", "t_func", "t_type", "t_operator", "t_decorator",
)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "tema"


def complete(fields: dict[str, str], dark: bool) -> dict[str, str]:
    """Deriva as cores que o tema de origem não definiu a partir de fundo e texto.

    Sem isso, um campo ausente herdaria o padrão do ``Theme`` (Catppuccin) e destoaria.
    """
    f = {k: v for k, v in fields.items() if col.parse(v) is not None}
    bg = f.get("editor_bg") or f.get("bg") or ("#1e1e1e" if dark else "#ffffff")
    fg = f.get("fg") or ("#d4d4d4" if dark else "#1f1f1f")
    f.setdefault("bg", bg)
    f.setdefault("editor_bg", bg)
    f.setdefault("fg", fg)

    def shade(amount: float) -> str:
        return col.mix(bg, fg, amount)

    d = {
        "fg_muted": col.mix(bg, fg, 0.5),
        "cursor": fg,
        "sidebar_bg": shade(0.04),
        "activity_bg": shade(0.07),
        "tabbar_bg": shade(0.04),
        "tab_act_bg": bg,
        "tab_act_fg": fg,
        "tab_in_fg": col.mix(bg, fg, 0.5),
        "panel_bg": shade(0.03),
        "floating_bg": shade(0.06),
        "sel_bg": col.mix(bg, f.get("accent", "#3794ff"), 0.35),
        "sel_fg": fg,
        "input_bg": shade(0.08),
        "border": shade(0.14),
        "btn_bg": shade(0.1),
        "btn_hover": shade(0.16),
        "btn_fg": fg,
        "btn_primary": f.get("accent", "#3794ff"),
        "btn_primary_fg": "#ffffff" if dark else "#000000",
        "scroll_bg": shade(0.03),
        "scroll_thumb": shade(0.18),
        "ok_fg": f.get("t_string", "#4ec9b0" if dark else "#008000"),
        "warn_fg": f.get("t_number", "#cca700" if dark else "#bf8803"),
        "err_fg": "#f14c4c" if dark else "#e51400",
        "accent": f.get("btn_primary", "#3794ff"),
        "t_keyword": "#569cd6" if dark else "#0000ff",
        "t_string": "#ce9178" if dark else "#a31515",
        "t_comment": col.mix(bg, fg, 0.45),
        "t_number": "#b5cea8" if dark else "#098658",
        "t_func": "#dcdcaa" if dark else "#795e26",
        "t_type": "#4ec9b0" if dark else "#267f99",
        "t_operator": fg,
        "t_decorator": "#dcdcaa" if dark else "#795e26",
    }
    for key in _REQUIRED:
        if key not in f:
            f[key] = d[key]
    return f


def _syntax_from_rules(rules: list[tuple[list[str], str]]) -> dict[str, str]:
    """Resolve cada campo ``t_*`` pelo escopo mais específico; empate vai para a regra mais tardia."""
    out: dict[str, str] = {}
    for target, prefixes in _SYNTAX_SCOPES.items():
        best: tuple[int, int, str] | None = None
        for order, (scopes, color) in enumerate(rules):
            for scope in scopes:
                for wanted in prefixes:
                    if scope == wanted or wanted.startswith(scope + "."):
                        weight = len(scope) * 2 + 1  # regra geral que cobre o alvo
                    elif scope.startswith(wanted + "."):
                        weight = len(wanted)  # regra mais específica: só se nada melhor existir
                    else:
                        continue
                    cand = (weight, order, color)
                    if best is None or cand[:2] >= best[:2]:
                        best = cand
        if best:
            out[target] = best[2]
    return out


def from_vscode(
    data: dict[str, Any], *, theme_id: str, name: str, ui_theme: str = ""
) -> ThemeSpec:
    """Tema de cores do VS Code (``colors`` + ``tokenColors``)."""
    colors = as_dict(data.get("colors"))
    ui = ui_theme or str(data.get("type", ""))
    bg_raw = colors.get("editor.background")
    if col.parse(bg_raw) is not None:
        dark = col.is_dark(col.normalize(bg_raw) or "#000000")
    else:
        dark = "light" not in ui and ui != "vs"
    bg = col.normalize(bg_raw) or ("#1e1e1e" if dark else "#ffffff")

    def pick(*keys: str, over: str | None = None) -> str | None:
        for key in keys:
            value = col.normalize(colors.get(key), over or bg)
            if value:
                return value
        return None

    fg = pick("editor.foreground", "foreground") or ("#d4d4d4" if dark else "#333333")
    fields: dict[str, str] = {"bg": bg, "editor_bg": bg, "fg": fg}
    mapping = {
        "fg_muted": ("descriptionForeground", "editorLineNumber.foreground"),
        "cursor": ("editorCursor.foreground",),
        "sidebar_bg": ("sideBar.background",),
        "activity_bg": ("activityBar.background",),
        "tabbar_bg": ("editorGroupHeader.tabsBackground",),
        "tab_act_bg": ("tab.activeBackground",),
        "tab_act_fg": ("tab.activeForeground",),
        "tab_in_fg": ("tab.inactiveForeground",),
        "panel_bg": ("panel.background",),
        "floating_bg": ("editorWidget.background", "menu.background", "dropdown.background"),
        "sel_bg": ("editor.selectionBackground", "list.activeSelectionBackground"),
        "sel_fg": ("editor.selectionForeground", "list.activeSelectionForeground"),
        "input_bg": ("input.background",),
        "border": ("panel.border", "editorGroup.border", "contrastBorder"),
        "btn_bg": ("button.secondaryBackground", "dropdown.background"),
        "btn_hover": ("button.secondaryHoverBackground", "list.hoverBackground"),
        "btn_fg": ("button.secondaryForeground",),
        "btn_primary": ("button.background",),
        "btn_primary_fg": ("button.foreground",),
        "scroll_thumb": ("scrollbarSlider.background",),
        "ok_fg": ("terminal.ansiGreen", "gitDecoration.addedResourceForeground"),
        "warn_fg": ("editorWarning.foreground", "list.warningForeground"),
        "err_fg": ("editorError.foreground", "errorForeground"),
        "accent": ("focusBorder", "textLink.foreground", "button.background"),
        "statusbar_bg": ("statusBar.background",),
        "statusbar_fg": ("statusBar.foreground",),
        "gutter_fg": ("editorLineNumber.foreground",),
        "gutter_active_fg": ("editorLineNumber.activeForeground",),
        "line_hl": ("editor.lineHighlightBackground",),
        "terminal_bg": ("terminal.background",),
        "terminal_fg": ("terminal.foreground",),
    }
    for field_name, keys in mapping.items():
        value = pick(*keys)
        if value:
            fields[field_name] = value

    rules: list[tuple[list[str], str]] = []
    for entry in data.get("tokenColors") or []:
        if not isinstance(entry, dict):
            continue
        settings = entry.get("settings") or {}
        color = col.normalize(settings.get("foreground"), bg)
        scope = entry.get("scope")
        if not color:
            continue
        if scope is None:
            fields.setdefault("fg", color)
            continue
        raw = scope if isinstance(scope, list) else str(scope).split(",")
        scopes = [s.strip().split()[-1] for s in raw if isinstance(s, str) and s.strip()]
        rules.append((scopes, color))
    fields.update(_syntax_from_rules(rules))
    return ThemeSpec(theme_id, name, dark, complete(fields, dark))


def from_zed(doc: dict[str, Any], *, prefix: str) -> list[ThemeSpec]:
    """Família de temas do Zed (``themes/*.json``): cada item de ``themes`` vira um tema."""
    specs: list[ThemeSpec] = []
    for item in doc.get("themes") or []:
        if not isinstance(item, dict):
            continue
        style = as_dict(item.get("style"))
        name = str(item.get("name") or "Zed")
        dark = str(item.get("appearance", "dark")).lower() != "light"
        bg = col.normalize(style.get("editor.background") or style.get("background")) or (
            "#1e1e1e" if dark else "#ffffff"
        )

        def get(*keys: str, _s=style, _bg=bg) -> str | None:
            for key in keys:
                value = col.normalize(_s.get(key), _bg)
                if value:
                    return value
            return None

        fields: dict[str, str] = {"bg": bg, "editor_bg": bg}
        table = {
            "fg": ("editor.foreground", "text"),
            "fg_muted": ("text.muted", "text.disabled"),
            "sidebar_bg": ("surface.background", "panel.background"),
            "activity_bg": ("title_bar.background", "surface.background"),
            "tabbar_bg": ("tab_bar.background",),
            "tab_act_bg": ("tab.active_background",),
            "tab_in_fg": ("text.muted",),
            "panel_bg": ("panel.background",),
            "floating_bg": ("elevated_surface.background",),
            "sel_bg": ("element.selected",),
            "input_bg": ("element.background",),
            "border": ("border",),
            "btn_bg": ("element.background",),
            "btn_hover": ("element.hover",),
            "scroll_thumb": ("scrollbar.thumb.background",),
            "ok_fg": ("success", "created"),
            "warn_fg": ("warning",),
            "err_fg": ("error",),
            "accent": ("text.accent",),
            "statusbar_bg": ("status_bar.background",),
            "gutter_fg": ("editor.line_number",),
            "gutter_active_fg": ("editor.active_line_number",),
            "line_hl": ("editor.active_line.background",),
            "terminal_bg": ("terminal.background",),
            "terminal_fg": ("terminal.foreground",),
        }
        for field_name, keys in table.items():
            value = get(*keys)
            if value:
                fields[field_name] = value
        players = style.get("players")
        if isinstance(players, list) and players and isinstance(players[0], dict):
            cur = col.normalize(players[0].get("cursor"), bg)
            sel = col.normalize(players[0].get("selection"), bg)
            if cur:
                fields["cursor"] = cur
            if sel:
                fields.setdefault("sel_bg", sel)
        syntax = as_dict(style.get("syntax"))

        def syn(*keys: str, _x=syntax, _bg=bg) -> str | None:
            for key in keys:
                entry = _x.get(key)
                if isinstance(entry, dict):
                    value = col.normalize(entry.get("color"), _bg)
                    if value:
                        return value
            return None

        syntax_map = {
            "t_keyword": ("keyword",),
            "t_string": ("string",),
            "t_comment": ("comment",),
            "t_number": ("number",),
            "t_func": ("function",),
            "t_type": ("type",),
            "t_operator": ("operator",),
            "t_decorator": ("attribute", "preproc"),
            "t_class": ("constructor", "type"),
            "t_variable": ("variable",),
            "t_constant": ("constant", "boolean"),
            "t_tag": ("tag",),
            "t_attr": ("attribute", "property"),
            "t_heading": ("title",),
            "t_regex": ("string.regex",),
            "t_escape": ("string.escape",),
            "t_link": ("link_uri", "link_text"),
            "t_namespace": ("namespace",),
        }
        for field_name, keys in syntax_map.items():
            value = syn(*keys)
            if value:
                fields[field_name] = value
        specs.append(ThemeSpec(f"{prefix}_{slug(name)}", name, dark, complete(fields, dark)))
    return specs


_VIM_GROUPS: dict[str, str] = {
    "Comment": "t_comment", "String": "t_string", "Character": "t_string",
    "Number": "t_number", "Float": "t_number", "Boolean": "t_constant",
    "Constant": "t_constant", "Function": "t_func", "Keyword": "t_keyword",
    "Statement": "t_keyword", "Conditional": "t_keyword", "Repeat": "t_keyword",
    "Exception": "t_keyword", "Type": "t_type", "Structure": "t_type",
    "StorageClass": "t_keyword", "Operator": "t_operator", "PreProc": "t_decorator",
    "Macro": "t_decorator", "Define": "t_decorator", "Include": "t_keyword",
    "Identifier": "t_variable", "Special": "t_escape", "SpecialChar": "t_escape",
    "Tag": "t_tag", "Title": "t_heading", "Underlined": "t_link", "Directory": "t_link",
    "Error": "t_invalid", "Delimiter": "t_operator",
    "@keyword": "t_keyword", "@string": "t_string", "@comment": "t_comment",
    "@number": "t_number", "@function": "t_func", "@type": "t_type",
    "@operator": "t_operator", "@variable": "t_variable", "@constant": "t_constant",
    "@tag": "t_tag", "@attribute": "t_attr", "@property": "t_attr",
    "@string.escape": "t_escape", "@string.regex": "t_regex", "@namespace": "t_namespace",
    "@markup.heading": "t_heading", "@markup.link": "t_link", "@module": "t_namespace",
}

_HL = re.compile(r"^\s*hi(?:ghlight)?!?\s+(?!clear\b|link\b|def\b)(@?[\w.@]+)\s+(.*)$", re.I)
_LINK = re.compile(r"^\s*hi(?:ghlight)?!?\s+(?:def\s+)?link\s+(@?[\w.@]+)\s+(@?[\w.@]+)", re.I)
_ATTR = re.compile(r"\b(guifg|guibg|gui)\s*=\s*(\S+)", re.I)


def _vim_groups_to_spec(
    groups: dict[str, dict[str, str]], *, theme_id: str, name: str, dark_hint: bool | None
) -> ThemeSpec | None:
    def color(group: str, key: str) -> str | None:
        return col.normalize(groups.get(group, {}).get(key))

    bg, fg = color("Normal", "bg"), color("Normal", "fg")
    if not (bg or fg):
        return None
    dark = dark_hint if dark_hint is not None else (col.is_dark(bg) if bg else True)
    bg = bg or ("#1e1e1e" if dark else "#ffffff")
    fields: dict[str, str] = {"bg": bg, "editor_bg": bg}
    if fg:
        fields["fg"] = fg
    pairs = {
        "sel_bg": ("Visual", "bg"),
        "line_hl": ("CursorLine", "bg"),
        "gutter_fg": ("LineNr", "fg"),
        "gutter_active_fg": ("CursorLineNr", "fg"),
        "cursor": ("Cursor", "bg"),
        "statusbar_bg": ("StatusLine", "bg"),
        "statusbar_fg": ("StatusLine", "fg"),
        "floating_bg": ("Pmenu", "bg"),
        "border": ("VertSplit", "fg"),
        "err_fg": ("ErrorMsg", "fg"),
        "warn_fg": ("WarningMsg", "fg"),
        "fg_muted": ("NonText", "fg"),
        "accent": ("Directory", "fg"),
        "sidebar_bg": ("NormalFloat", "bg"),
    }
    for field_name, (group, key) in pairs.items():
        value = color(group, key)
        if value:
            fields[field_name] = value
    for group, target in _VIM_GROUPS.items():
        value = color(group, "fg")
        if value and (target not in fields or not group.startswith("@")):
            fields.setdefault(target, value)
    return ThemeSpec(theme_id, name, dark, complete(fields, dark))


def from_vim(text: str, *, theme_id: str, name: str) -> ThemeSpec | None:
    """Esquema de cores ``.vim`` simples: linhas ``hi Grupo guifg=#... guibg=#...``."""
    groups: dict[str, dict[str, str]] = {}
    links: dict[str, str] = {}
    dark_hint: bool | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith('"'):
            continue
        bg_set = re.match(r"set\s+background\s*=\s*(dark|light)", stripped, re.I)
        if bg_set:
            dark_hint = bg_set.group(1).lower() == "dark"
            continue
        link = _LINK.match(line)
        if link:
            links[link.group(1)] = link.group(2)
            continue
        m = _HL.match(line)
        if not m:
            continue
        attrs = {k.lower(): v for k, v in _ATTR.findall(m.group(2))}
        entry = groups.setdefault(m.group(1), {})
        if "guifg" in attrs:
            entry["fg"] = attrs["guifg"]
        if "guibg" in attrs:
            entry["bg"] = attrs["guibg"]
    for src, dst in links.items():
        if src not in groups and dst in groups:
            groups[src] = dict(groups[dst])
    return _vim_groups_to_spec(groups, theme_id=theme_id, name=name, dark_hint=dark_hint)


_LUA_HL = re.compile(r"""['"]([@\w.]+)['"]\s*,\s*\{([^{}]*)\}""")
_LUA_ATTR = re.compile(r"""\b(fg|bg|foreground|background)\s*=\s*['"](#[0-9a-fA-F]{3,8})['"]""")


def from_nvim_lua(text: str, *, theme_id: str, name: str) -> ThemeSpec | None:
    """Esquema Neovim em Lua escrito com cores literais (``nvim_set_hl(0, "Grupo", { fg = "#..." })``).

    Paletas montadas por variáveis ou funções não são avaliadas: nada de Lua é executado.
    """
    groups: dict[str, dict[str, str]] = {}
    for group, body in _LUA_HL.findall(text):
        attrs = dict(_LUA_ATTR.findall(body))
        fg = attrs.get("fg") or attrs.get("foreground")
        bg = attrs.get("bg") or attrs.get("background")
        entry = groups.setdefault(group, {})
        if fg:
            entry["fg"] = fg
        if bg:
            entry["bg"] = bg
    dark_hint = None
    m = re.search(r"vim\.o\.background\s*=\s*['\"](dark|light)['\"]", text)
    if m:
        dark_hint = m.group(1) == "dark"
    return _vim_groups_to_spec(groups, theme_id=theme_id, name=name, dark_hint=dark_hint)


def assemble(theme_id: str, name: str, fields: dict[str, str | None], dark: bool | None = None) -> ThemeSpec:
    """Monta o ``ThemeSpec`` a partir de campos já mapeados (cores em qualquer formato aceito).

    Cores com alfa são misturadas sobre o fundo e os campos ausentes são derivados dele; ``dark``
    sai da luminosidade do fundo quando não for informado.
    """
    raw_bg = fields.get("editor_bg") or fields.get("bg")
    bg = col.normalize(raw_bg) if raw_bg else None
    if dark is None:
        dark = col.is_dark(bg) if bg else True
    base = bg or ("#1e1e1e" if dark else "#ffffff")
    clean: dict[str, str] = {}
    for key, value in fields.items():
        color = col.normalize(value, base) if value else None
        if color:
            clean[key] = color
    clean["bg"] = clean.get("bg", base)
    clean["editor_bg"] = clean.get("editor_bg", clean["bg"])
    return ThemeSpec(theme_id, name, dark, complete(clean, dark))


def from_scope_rules(
    theme_id: str,
    name: str,
    *,
    fields: dict[str, str | None],
    rules: list[tuple[list[str], str]],
    dark: bool | None = None,
) -> ThemeSpec:
    """Tema de formatos baseados em escopos TextMate (Sublime, Atom): UI em ``fields``, realce em ``rules``."""
    raw_bg = fields.get("editor_bg") or fields.get("bg")
    bg = col.normalize(raw_bg) if raw_bg else None
    cleaned: list[tuple[list[str], str]] = []
    for scopes, color in rules:
        normal = col.normalize(color, bg)
        if normal:
            cleaned.append((scopes, normal))
    merged: dict[str, str | None] = {**_syntax_from_rules(cleaned), **fields}
    return assemble(theme_id, name, merged, dark)


def selector_scopes(selector: str) -> list[str]:
    """Escopos de um seletor do Sublime/TextMate: o último termo de cada alternativa, sem exclusões."""
    scopes: list[str] = []
    for alt in selector.split(","):
        terms: list[str] = []
        skip_next = False
        for token in alt.split():
            if skip_next:
                skip_next = False
            elif token in ("-", "&", "|"):
                skip_next = True
            elif token[0] in "-&|(":
                continue
            elif not token.startswith("meta."):
                terms.append(token)
        if terms:
            scopes.append(terms[-1].lstrip("."))
    return scopes
