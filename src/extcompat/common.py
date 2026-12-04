"""Helpers compartilhados pelos leitores de extensões (leitura segura de arquivos, snippets, linguagens)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .jsonc import as_dict, loads_jsonc
from .model import SnippetSpec

MAX_FILE_BYTES = 5 * 1024 * 1024

# Ids de linguagem do VS Code que diferem dos do Codis.
LANG_ALIASES = {
    "shellscript": "shell", "bash": "shell", "sh": "shell", "zsh": "shell",
    "dockerfile": "docker", "javascriptreact": "javascript", "typescriptreact": "typescript",
    "jsonc": "json", "json5": "json", "plaintext": "text", "bat": "bat", "c++": "cpp",
    "c#": "csharp", "objective-c": "c", "vue-html": "html", "handlebars": "html",
    "scss": "scss", "postcss": "css", "rst": "text", "restructuredtext": "text",
    "powershell": "powershell", "terraform": "hcl", "dockercompose": "yaml",
}

# Nomes curtos de escopo e de modo (``source.js``, ``js-mode``) que diferem dos ids do Codis.
_SHORT_LANG = {
    "js": "javascript", "jsx": "javascript", "js2": "javascript", "ts": "typescript",
    "tsx": "typescript", "py": "python", "rb": "ruby", "rs": "rust", "yml": "yaml",
    "md": "markdown", "cs": "csharp", "c++": "cpp", "cc": "cpp", "sh": "shell",
    "shell-script": "shell", "bash": "shell", "zsh": "shell", "html5": "html", "htm": "html",
    "text": "text", "plain": "text", "pl": "perl", "kt": "kotlin", "tex": "latex",
    "emacs-lisp": "elisp", "objc": "c", "objective-c": "c", "ps1": "powershell",
}


def lang_id(raw: str) -> str:
    key = raw.strip().lower()
    return LANG_ALIASES.get(key, key)


def scope_lang(selector: str) -> str | None:
    """Id de linguagem para um escopo TextMate/Sublime/Atom (``source.python``, ``.source.js``)."""
    for scope in re.split(r"[\s,]+", selector.strip()):
        scope = scope.lstrip(".")
        parts = scope.split(".")
        if len(parts) < 2:
            continue
        head, name = parts[0], parts[1]
        if head == "text":
            if name == "html":
                return "markdown" if parts[-1] == "markdown" else "html"
            return {"xml": "xml", "plain": "text", "tex": "latex"}.get(name, name)
        if head in ("source", "embedded"):
            if name == "css" and len(parts) > 2 and parts[2] in ("scss", "less", "sass"):
                return parts[2]
            return _SHORT_LANG.get(name, lang_id(name))
    return None


def mode_lang(mode: str) -> str:
    """Id de linguagem para o nome de um modo (``python-mode``, ``c++-ts-mode``)."""
    name = re.sub(r"(-ts)?-mode$", "", mode.strip().lower())
    return _SHORT_LANG.get(name, lang_id(name))


def title_of(ident: str) -> str:
    return ident.replace("-", " ").replace("_", " ").strip().title() or ident


def safe_path(root: Path, rel: str) -> Path | None:
    """Resolve ``rel`` dentro de ``root``; recusa caminhos que escapam da pasta."""
    try:
        target = (root / rel).resolve()
        target.relative_to(root.resolve())
    except (ValueError, OSError):
        return None
    return target


def read_bytes(root: Path, rel: str) -> bytes | None:
    target = safe_path(root, rel)
    if target is None or not target.is_file():
        return None
    try:
        if target.stat().st_size > MAX_FILE_BYTES:
            return None
        return target.read_bytes()
    except OSError:
        return None


def read_json(root: Path, rel: str) -> Any:
    raw = read_bytes(root, rel)
    if raw is None:
        return None
    try:
        return loads_jsonc(raw.decode("utf-8", errors="replace"))
    except (ValueError, RecursionError):
        return None


def decode(raw: bytes) -> str:
    """Texto de um arquivo de extensão: UTF-8 (com ou sem BOM), sem estourar em bytes inválidos."""
    return raw.decode("utf-8-sig", errors="replace")


def parse_language_configuration(
    data: dict[str, Any],
) -> tuple[str | None, tuple[str, str] | None, list[tuple[str, str]]]:
    """Lê ``language-configuration.json``: comentário de linha, de bloco e pares de colchetes."""
    comments = as_dict(data.get("comments"))
    line = comments.get("lineComment")
    if isinstance(line, dict):
        line = line.get("comment")
    block = comments.get("blockComment")
    block_t = (str(block[0]), str(block[1])) if isinstance(block, list) and len(block) == 2 else None
    pairs: list[tuple[str, str]] = []
    for item in data.get("brackets") or data.get("autoClosingPairs") or []:
        if isinstance(item, list) and len(item) == 2:
            pairs.append((str(item[0]), str(item[1])))
        elif isinstance(item, dict) and "open" in item and "close" in item:
            pairs.append((str(item["open"]), str(item["close"])))
    return (str(line) if line else None), block_t, pairs


def parse_snippets(data: Any, lang: str) -> list[SnippetSpec]:
    """Snippets no formato do VS Code; ``prefix`` em lista vira um snippet por prefixo."""
    out: list[SnippetSpec] = []
    if not isinstance(data, dict):
        return out
    for name, entry in data.items():
        if not isinstance(entry, dict):
            continue
        body = entry.get("body", "")
        text = "\n".join(str(x) for x in body) if isinstance(body, list) else str(body)
        prefixes = entry.get("prefix", name)
        if not isinstance(prefixes, list):
            prefixes = [prefixes]
        desc = str(entry.get("description") or name)
        for prefix in prefixes:
            if isinstance(prefix, str) and prefix and text:
                out.append(SnippetSpec(lang, prefix, text, desc))
    return out


def simple_tokens(
    *,
    line_comment: str | None = None,
    block_comment: tuple[str, str] | None = None,
    keywords: list[str] | tuple[str, ...] = (),
    constants: list[str] | tuple[str, ...] = (),
    builtins: list[str] | tuple[str, ...] = (),
    types: list[str] | tuple[str, ...] = (),
    strings: bool = True,
    numbers: bool = True,
) -> tuple[list[tuple[str, str]], list[str]]:
    """Realce básico a partir de listas de palavras: comentários, strings, números e palavras-chave.

    Serve aos formatos que só informam vocabulário (Emacs, Brackets) e não uma gramática.
    """

    def words_re(words: list[str] | tuple[str, ...]) -> str | None:
        uniq = sorted({w for w in words if w and len(w) <= 40}, key=lambda w: (-len(w), w))[:400]
        if not uniq:
            return None
        alt = "|".join(re.escape(w) for w in uniq)
        return rf"\b(?:{alt})\b" if all(re.fullmatch(r"\w+", w) for w in uniq) else f"(?:{alt})"

    tokens: list[tuple[str, str]] = []
    if block_comment and all(block_comment):
        tokens.append(
            ("comment_block", re.escape(block_comment[0].strip()) + r"[\s\S]{0,8000}?" + re.escape(block_comment[1].strip()))
        )
    if line_comment and line_comment.strip():
        tokens.append(("comment_line", re.escape(line_comment.strip()) + r"[^\n]*"))
    if strings:
        tokens.append(("string", r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''))
    if numbers:
        tokens.append(("number", r"\b\d[\d_]*(?:\.\d+)?\b"))
    for tag, words in (("keyword", keywords), ("bool", constants), ("builtin", builtins), ("class_name", types)):
        pattern = words_re(words)
        if pattern:
            tokens.append((tag, pattern))
    listed = [w for w in (*keywords, *constants, *builtins) if w.isidentifier()]
    return tokens, sorted(set(listed))[:500]
