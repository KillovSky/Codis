"""Tradução de gramáticas TextMate (``.tmLanguage.json`` e ``.tmLanguage`` plist) para o realce do Codis.

O Codis realça com uma lista de ``(tag, regex)`` aplicada linha a linha; uma gramática
TextMate é uma máquina de estados. A tradução é de melhor esforço: regras ``match`` viram
tokens, e regras ``begin``/``end`` viram um token que cobre do início ao fim. O que não
cabe (``end`` com referência ao ``begin``, regex que o Python não entende) é descartado.
Como o realce roda na thread da interface, padrões com risco de backtracking explosivo
também são recusados.
"""

from __future__ import annotations

import json
import plistlib
import re
from typing import Any

from .jsonc import as_dict, loads_jsonc

MAX_TOKENS = 300
MAX_PATTERN_LEN = 1500
# Tamanho máximo de um trecho delimitado; evita que uma aspa solta pinte o arquivo inteiro.
_SPAN_LIMIT = {"default": 2000, "comment_block": 8000}
_MAX_DEPTH = 6

# Escopo (prefixo) -> tag do realce do Codis. A primeira correspondência vence.
_SCOPE_TAGS: tuple[tuple[str, str], ...] = (
    ("comment.block", "comment_block"),
    ("comment", "comment_line"),
    ("string.regexp", "regexp"),
    ("string.template", "string_tmpl"),
    ("string", "string"),
    ("constant.numeric", "number"),
    ("constant.character.escape", "escape"),
    ("constant.language", "bool"),
    ("constant.other", "bool"),
    ("constant", "bool"),
    ("keyword.operator", "operator"),
    ("keyword.control.directive", "directive"),
    ("keyword", "keyword"),
    ("storage", "storage"),
    ("entity.name.function.decorator", "decorator"),
    ("meta.decorator", "decorator"),
    ("meta.function-call", "func_call"),
    ("entity.name.function", "func_def"),
    ("support.function", "builtin"),
    ("support.class", "builtin"),
    ("support.constant", "builtin"),
    ("support.type", "class_name"),
    ("entity.name.type", "class_name"),
    ("entity.name.class", "class_name"),
    ("entity.other.inherited-class", "class_name"),
    ("entity.name.tag", "tag_open"),
    ("entity.other.attribute-name", "attr_name"),
    ("markup.heading", "heading"),
    ("markup.bold", "bold"),
    ("markup.italic", "italic"),
    ("markup.underline.link", "link"),
    ("markup.quote", "blockquote"),
    ("variable", "variable"),
    ("invalid", "bool"),
)

_POSIX = {
    "alpha": "a-zA-Z", "digit": "0-9", "alnum": "a-zA-Z0-9", "upper": "A-Z", "lower": "a-z",
    "space": r"\s", "word": r"\w", "xdigit": "0-9a-fA-F", "punct": r"!-/:-@\[-`{-~",
    "blank": r" \t",
}
_PROP = {
    "alpha": r"[^\W\d_]", "alnum": r"[^\W_]", "digit": r"\d", "upper": r"[A-Z]",
    "lower": r"[a-z]", "space": r"\s", "word": r"\w", "l": r"[^\W\d_]", "lu": r"[A-Z]",
    "ll": r"[a-z]", "n": r"\d", "nd": r"\d",
}
# Quantificador aplicado a um grupo que já termina em quantificador: ``(a+)+``, ``(.*)*``.
_NESTED_QUANT = re.compile(r"\((?:[^()\\]|\\.)*[+*]\)[+*{]")


def load_grammar(raw: bytes | str) -> dict[str, Any]:
    """Lê uma gramática em JSON/JSONC ou em plist XML."""
    data = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    stripped = data.lstrip()
    if stripped.startswith(b"<"):
        return plistlib.loads(data)
    return loads_jsonc(data.decode("utf-8-sig", errors="replace"))


def scope_to_tag(scope: str) -> str | None:
    for prefix, tag in _SCOPE_TAGS:
        if scope == prefix or scope.startswith(prefix + "."):
            return tag
    return None


def translate_regex(pattern: str) -> str | None:
    """Converte Oniguruma em regex do Python; ``None`` se não for confiável."""
    if not pattern or len(pattern) > MAX_PATTERN_LEN:
        return None
    p = pattern.replace("\\G", "")
    flags = ""
    lead = re.match(r"\(\?([imsx]+)\)", p)
    if lead:
        flags = lead.group(1).replace("x", "")
        p = p[lead.end():]
    p = re.sub(r"\(\?<([A-Za-z_]\w*)>", "(?:", p)  # grupo nomeado vira não capturante
    p = re.sub(r"\(\?P?<([A-Za-z_]\w*)>", "(?:", p)
    p = p.replace("\\h", "[0-9a-fA-F]").replace("\\H", "[^0-9a-fA-F]")
    p = p.replace("\\z", r"\Z").replace("\\Z", r"(?=\n?\Z)")
    p = re.sub(r"\\p\{\^?(\w+)\}", lambda m: _PROP.get(m.group(1).lower(), r"\w"), p)
    p = re.sub(
        r"\[:(\^?)(\w+):\]",
        lambda m: _POSIX.get(m.group(2), "") if not m.group(1) else "",
        p,
    )
    if _NESTED_QUANT.search(p):
        return None
    if flags:
        p = f"(?{flags}:{p})"
    try:
        re.compile(p, re.MULTILINE)
    except (re.error, RecursionError):
        return None
    return p


def _keywords_in(pattern: str) -> list[str]:
    words: list[str] = []
    for group in re.findall(r"\((?:\?:)?([\w|]+)\)", pattern):
        if "|" in group:
            words.extend(w for w in group.split("|") if len(w) >= 2 and w.isidentifier())
    return words


class _Collector:
    def __init__(self, repository: dict[str, Any]) -> None:
        self.repo = repository
        self.delimited: list[tuple[str, str]] = []
        self.plain: list[tuple[str, str]] = []
        self.keywords: list[str] = []
        self._seen: set[str] = set()

    def walk(self, rules: Any, depth: int = 0, trail: tuple[str, ...] = ()) -> None:
        if not isinstance(rules, list) or depth > _MAX_DEPTH:
            return
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            include = rule.get("include")
            if isinstance(include, str):
                if include.startswith("#") and include[1:] not in trail:
                    target = self.repo.get(include[1:])
                    if isinstance(target, dict):
                        self.walk([target], depth + 1, (*trail, include[1:]))
                continue
            scope = str(rule.get("name") or rule.get("contentName") or "")
            tag = scope_to_tag(scope) if scope else None
            if "match" in rule and tag:
                self._add_match(tag, rule["match"])
            elif "begin" in rule and "end" in rule and tag:
                self._add_span(tag, rule["begin"], rule["end"])
            if isinstance(rule.get("patterns"), list):
                self.walk(rule["patterns"], depth + 1, trail)

    def _add_match(self, tag: str, match: Any) -> None:
        if not isinstance(match, str):
            return
        pat = translate_regex(match)
        if pat and pat not in self._seen:
            self._seen.add(pat)
            self.plain.append((tag, pat))
            if tag in ("keyword", "storage", "bool", "builtin"):
                self.keywords.extend(_keywords_in(match))

    def _add_span(self, tag: str, begin: Any, end: Any) -> None:
        if not (isinstance(begin, str) and isinstance(end, str)) or re.search(r"\\\d", end):
            return
        b = translate_regex(begin)
        if b is None:
            return
        if end.strip() in ("$", "\\n", "(?=$)", "$\\n?"):
            body = f"{b}[^\\n]*"
        else:
            e = translate_regex(end)
            if e is None:
                return
            limit = _SPAN_LIMIT["comment_block"] if tag == "comment_block" else _SPAN_LIMIT["default"]
            body = f"{b}[\\s\\S]{{0,{limit}}}?(?:{e})"
        if body not in self._seen and len(body) <= MAX_PATTERN_LEN * 2:
            self._seen.add(body)
            self.delimited.append((tag, body))


def grammar_to_tokens(grammar: dict[str, Any]) -> tuple[list[tuple[str, str]], list[str]]:
    """Devolve ``(tokens, palavras-chave)``; tokens com nomes únicos, prontos para ``register_language``."""
    repo = as_dict(grammar.get("repository"))
    collector = _Collector(repo)
    collector.walk(grammar.get("patterns"))
    ordered = collector.delimited + collector.plain
    counts: dict[str, int] = {}
    tokens: list[tuple[str, str]] = []
    for tag, pat in ordered[:MAX_TOKENS]:
        counts[tag] = counts.get(tag, 0) + 1
        name = tag if counts[tag] == 1 else f"{tag}_{counts[tag]}"
        tokens.append((name, pat))
    keywords = sorted(set(collector.keywords))[:500]
    try:
        re.compile("|".join(f"(?P<{n}>{p})" for n, p in tokens), re.MULTILINE)
    except re.error:
        # Uma combinação inválida (rara) derruba só a gramática, não a extensão.
        return [], keywords
    return tokens, keywords


def dumps_debug(tokens: list[tuple[str, str]]) -> str:  # pragma: no cover - auxiliar de depuração
    return json.dumps(tokens, ensure_ascii=False, indent=1)
