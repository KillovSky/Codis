"""Leitor de JSON com comentários e vírgulas finais (o ``JSONC`` do VS Code)."""

from __future__ import annotations

import json
from typing import Any


def strip_jsonc(text: str) -> str:
    """Remove comentários ``//`` e ``/* */`` e vírgulas antes de ``}`` ou ``]``."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] not in "\r\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(" ")
        else:
            out.append(ch)
            i += 1
    cleaned = "".join(out)

    result: list[str] = []
    i, n = 0, len(cleaned)
    while i < n:
        ch = cleaned[i]
        if ch == '"':
            j = i + 1
            while j < n and cleaned[j] != '"':
                j += 2 if cleaned[j] == "\\" else 1
            result.append(cleaned[i : j + 1])
            i = j + 1
        elif ch == ",":
            j = i + 1
            while j < n and cleaned[j] in " \t\r\n":
                j += 1
            if j < n and cleaned[j] in "}]":
                i += 1
            else:
                result.append(ch)
                i += 1
        else:
            result.append(ch)
            i += 1
    return "".join(result)


def loads_jsonc(text: str) -> Any:
    """``json.loads`` tolerante a BOM, comentários e vírgulas finais."""
    return json.loads(strip_jsonc(text.lstrip("\ufeff")))


def as_dict(value: Any) -> dict[str, Any]:
    """``value`` se for um objeto JSON; senão um dicionário vazio (dados de terceiros não são confiáveis)."""
    return value if isinstance(value, dict) else {}
