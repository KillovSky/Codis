"""Peças compartilhadas pelos formatos que usam gramáticas e snippets no estilo TextMate.

Sublime Text, bundles do TextMate, plugins do JetBrains (com bundle TextMate) e do Eclipse
(TM4E) guardam a mesma coisa em arquivos de nomes diferentes. Aqui ficam a leitura de
``.sublime-syntax``, de ``.tmLanguage``, de ``.tmPreferences`` e de ``.tmSnippet``.
"""

from __future__ import annotations

import plistlib
import re
from typing import Any

from .. import textmate, yamlite
from ..common import lang_id, scope_lang
from ..jsonc import as_dict
from ..model import Extension, LanguageSpec, SnippetSpec
from ..themes import slug

MAX_RULES = 3000
_VARIABLE = re.compile(r"\{\{(\w+)\}\}")
_VERBOSE_FLAG = re.compile(r"^\(\?([imsx]*x[imsx]*)\)")


def strip_verbose(pattern: str) -> str:
    """Tira comentários e espaços de um regex em modo ``(?x)``, que o realce do Codis não usa."""
    lead = _VERBOSE_FLAG.match(pattern)
    if not lead:
        return pattern
    flags = lead.group(1).replace("x", "")
    body = pattern[lead.end() :]
    out: list[str] = []
    i, in_class = 0, False
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            out.append(body[i : i + 2])
            i += 2
            continue
        if in_class:
            out.append(ch)
            in_class = ch != "]"
        elif ch == "[":
            in_class = True
            out.append(ch)
        elif ch == "#":
            while i < len(body) and body[i] != "\n":
                i += 1
        elif not ch.isspace():
            out.append(ch)
        i += 1
    return (f"(?{flags})" if flags else "") + "".join(out)


def syntax_to_grammar(doc: dict[str, Any]) -> dict[str, Any]:
    """Converte um ``.sublime-syntax`` (já lido do YAML) em gramática no formato TextMate."""
    variables = {str(k): str(v) for k, v in as_dict(doc.get("variables")).items()}
    contexts = {k: v for k, v in as_dict(doc.get("contexts")).items() if isinstance(v, list)}

    def expand(text: str) -> str:
        for _ in range(4):
            new = _VARIABLE.sub(lambda m: variables.get(m.group(1), m.group(0)), text)
            if new == text:
                break
            text = new
        return strip_verbose(text)

    def capture_scope(rule: dict[str, Any]) -> str | None:
        caps = as_dict(rule.get("captures"))
        scopes = [str(v) for v in caps.values() if isinstance(v, str)]
        return scopes[0] if len(scopes) == 1 else None

    def meta_scope(rules: list[Any]) -> str | None:
        for item in rules:
            if isinstance(item, dict):
                value = item.get("meta_scope") or item.get("meta_content_scope")
                if isinstance(value, str):
                    return value
        return None

    def pop_match(rules: list[Any]) -> str | None:
        for item in rules:
            if isinstance(item, dict) and item.get("pop") and isinstance(item.get("match"), str):
                return expand(item["match"])
        return None

    budget = [MAX_RULES]

    def convert(rule: Any) -> dict[str, Any] | None:
        if not isinstance(rule, dict) or budget[0] <= 0:
            return None
        budget[0] -= 1
        include = rule.get("include")
        if isinstance(include, str):
            return {"include": f"#{include}"} if include in contexts else None
        match = rule.get("match")
        if not isinstance(match, str):
            return None
        scope = rule.get("scope") if isinstance(rule.get("scope"), str) else capture_scope(rule)
        push = rule.get("push")
        if isinstance(push, str) and push in contexts:
            inner = contexts[push]
            end, name = pop_match(inner), meta_scope(inner) or scope
            if end and name:
                return {"begin": expand(match), "end": end, "name": name, "patterns": [{"include": f"#{push}"}]}
        if scope and not rule.get("pop"):
            return {"match": expand(match), "name": scope}
        return None

    repository: dict[str, Any] = {}
    for name, rules in contexts.items():
        converted = [c for c in (convert(r) for r in rules) if c]
        repository[name] = {"patterns": converted}
    return {"patterns": [{"include": "#main"}] if "main" in repository else [], "repository": repository}


def preferences_comments(plists: list[bytes]) -> dict[str, tuple[str | None, tuple[str, str] | None]]:
    """Comentário de linha e de bloco por escopo, a partir de arquivos ``.tmPreferences``."""
    out: dict[str, tuple[str | None, tuple[str, str] | None]] = {}
    for raw in plists:
        try:
            data = plistlib.loads(raw)
        except Exception:  # plist inválido de terceiros; só este arquivo é perdido
            continue
        scope = data.get("scope") if isinstance(data, dict) else None
        variables = as_dict(data.get("settings")).get("shellVariables") if isinstance(data, dict) else None
        if not isinstance(scope, str) or not isinstance(variables, list):
            continue
        values = {str(v.get("name")): str(v.get("value", "")) for v in variables if isinstance(v, dict)}
        line = values.get("TM_COMMENT_START")
        block = None
        if values.get("TM_COMMENT_START_2") and values.get("TM_COMMENT_END_2"):
            block = (values["TM_COMMENT_START_2"].strip(), values["TM_COMMENT_END_2"].strip())
        if line is not None or block:
            out[scope.split(",")[0].strip()] = ((line or "").strip() or None, block)
    return out


def language_from_grammar(
    grammar: dict[str, Any],
    ext: Extension,
    known: set[str],
    *,
    fallback: str,
    extensions: list[str] | None = None,
    comments: dict[str, tuple[str | None, tuple[str, str] | None]] | None = None,
) -> None:
    """Acrescenta a linguagem da gramática a ``ext`` (ou registra por que foi deixada de fora)."""
    scope = str(grammar.get("scopeName") or grammar.get("scope") or "")
    name = str(grammar.get("name") or fallback)
    lid = scope_lang(scope) or lang_id(slug(name).replace("_", "-"))
    if lid in known:
        note = f"linguagem '{lid}' já existe no Codis (realce nativo mantido)"
        if note not in ext.ignored:
            ext.ignored.append(note)
        return
    raw_types = extensions if extensions is not None else grammar.get("fileTypes") or []
    suffixes = [e if str(e).startswith(".") else f".{e}" for e in raw_types if isinstance(e, str) and e]
    if not suffixes:
        return
    spec = LanguageSpec(id=lid, label=name, extensions=[s.lower() for s in suffixes])
    prefs = comments or {}
    for key, (line, block) in prefs.items():
        if scope and (scope == key or scope.startswith(key + ".") or key.startswith(scope + ".")):
            spec.comment, spec.comment_block = line, block
            break
    try:
        spec.patterns, spec.keywords = textmate.grammar_to_tokens(grammar)
    except Exception as exc:
        ext.warnings.append(f"gramática de '{lid}' não pôde ser lida: {type(exc).__name__}")
    if not any(lg.id == lid for lg in ext.languages):
        ext.languages.append(spec)


def load_sublime_syntax(text: str) -> dict[str, Any]:
    doc = yamlite.loads(text)
    if not isinstance(doc, dict):
        raise ValueError("o arquivo de sintaxe não é um mapa YAML")
    return doc


def lang_snippets(scope_text: str, trigger: str, body: str, desc: str) -> list[SnippetSpec]:
    """Um snippet por linguagem citada em ``scope_text`` (``source.js, source.ts``)."""
    langs: list[str] = []
    for part in scope_text.split(","):
        lang = scope_lang(part.strip())
        if lang and lang not in langs:
            langs.append(lang)
    return [SnippetSpec(lang, trigger, body, desc) for lang in langs]
