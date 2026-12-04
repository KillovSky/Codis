"""Leitor mínimo de CSS e LESS para extrair cores de temas (Pulsar/Atom e Brackets).

Não é um compilador de LESS. Entende regras aninhadas (com ``&``), variáveis ``@nome: valor;``
com cores literais e as funções ``lighten``, ``darken`` e ``fade``. Mixins, importações,
operações e o resto da linguagem são ignorados.
"""

from __future__ import annotations

import re

from . import colors as col

MAX_RULES = 20000
_VAR_DEF = re.compile(r"^\s*@([\w-]+)\s*:\s*([^;]+);", re.MULTILINE)
_FUNC = re.compile(r"^(lighten|darken|fade|fadein|fadeout)\(\s*(.+?)\s*,\s*([\d.]+)%?\s*\)$", re.IGNORECASE)
_MIXIN = re.compile(r"^\.[\w-]+\s*\(")
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'(])//[^\n]*", re.DOTALL)


def strip_comments(text: str) -> str:
    return _COMMENT.sub(" ", text)


def variables(text: str) -> dict[str, str]:
    """Variáveis ``@nome`` com o valor já resolvido para ``#rrggbb`` (as que não forem cor ficam de fora)."""
    raw = {m.group(1): m.group(2).strip() for m in _VAR_DEF.finditer(strip_comments(text))}
    resolved: dict[str, str] = {}
    for name in raw:
        value = resolve(raw[name], raw, depth=0)
        if value:
            resolved[name] = value
    return resolved


def resolve(value: str, table: dict[str, str], depth: int = 0) -> str | None:
    """Cor (``#rrggbb`` ou com alfa) para ``value``: literal, ``@variável`` ou função de cor."""
    value = value.strip().rstrip(";").strip()
    if depth > 8 or not value:
        return None
    if value.startswith("@"):
        ref = value.lstrip("@").lstrip("{").rstrip("}")
        target = table.get(ref)
        return resolve(target, table, depth + 1) if target is not None else None
    func = _FUNC.match(value)
    if func:
        base = resolve(func.group(2), table, depth + 1)
        if base is None:
            return None
        name, amount = func.group(1).lower(), float(func.group(3)) / 100
        if name == "lighten":
            return col.shift_lightness(base, amount)
        if name == "darken":
            return col.shift_lightness(base, -amount)
        parsed = col.parse(base)
        if parsed is None:
            return None
        alpha = amount if name == "fade" else min(1.0, parsed[3] + amount) if name == "fadein" else max(0.0, parsed[3] - amount)
        return f"{col.to_hex(*parsed[:3])}{round(alpha * 255):02x}"
    return value if col.parse(value) is not None else None


def parse_rules(text: str, table: dict[str, str] | None = None) -> list[tuple[str, dict[str, str]]]:
    """Regras achatadas: ``(seletor completo, {propriedade: valor})``, com ``&`` já expandido."""
    text = strip_comments(text)
    rules: list[tuple[str, dict[str, str]]] = []
    stack: list[list[str] | None] = []
    props: list[dict[str, str]] = []
    buf: list[str] = []
    in_string = ""

    def selectors_of(header: str, parents: list[str]) -> list[str]:
        own = [s.strip() for s in header.split(",") if s.strip()]
        if not parents:
            return own
        out: list[str] = []
        for parent in parents:
            for sel in own:
                out.append(sel.replace("&", parent) if "&" in sel else f"{parent} {sel}")
        return out

    def flush_declaration() -> None:
        decl = "".join(buf).strip().rstrip(";").strip()
        buf.clear()
        if props and ":" in decl and not decl.startswith("@"):
            name, _, val = decl.partition(":")
            props[-1][name.strip().lower()] = val.strip()

    for ch in text:
        if in_string:
            buf.append(ch)
            if ch == in_string:
                in_string = ""
            continue
        if ch in "\"'":
            in_string = ch
            buf.append(ch)
        elif ch == "{":
            header = "".join(buf).strip()
            buf.clear()
            props.append({})
            inside_skipped = bool(stack) and stack[-1] is None
            if inside_skipped or header.startswith("@") or _MIXIN.match(header):
                stack.append(None)  # @media, @keyframes e mixins: nada do que há dentro entra
                continue
            stack.append(selectors_of(header, stack[-1] if stack else []))
            if len(rules) > MAX_RULES:
                break
        elif ch == "}":
            flush_declaration()
            if stack:
                sels = stack.pop()
                decl = props.pop()
                if decl and sels is not None:
                    for sel in sels:
                        rules.append((sel, dict(decl)))
        elif ch == ";":
            flush_declaration()
        else:
            buf.append(ch)
    if table:
        for _, decl in rules:
            for key, val in decl.items():
                if "@" in val:
                    resolved = resolve(val, table)
                    if resolved:
                        decl[key] = resolved
    return rules
