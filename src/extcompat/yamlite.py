"""Leitor de um subconjunto de YAML, o suficiente para ``.sublime-syntax``.

Aceita mapas e listas por indentação, listas e mapas em linha (``[a, b]``, ``{a: 1}``), strings
simples, entre aspas simples e duplas, blocos ``|`` e ``>``, comentários e o cabeçalho ``%YAML``.
Não há âncoras, tags nem documentos múltiplos. O que não for reconhecido levanta ``ValueError``.
"""

from __future__ import annotations

import re
from typing import Any

MAX_DEPTH = 40
_NUMBER = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")
_KEY = re.compile(r"""^(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"\[{\-?:][^#]*?|-[^\s#][^#]*?)\s*:(?:\s+|$)(?P<rest>.*)$""")


class _Line:
    __slots__ = ("indent", "text", "raw_number")

    def __init__(self, indent: int, text: str, raw_number: int) -> None:
        self.indent, self.text, self.raw_number = indent, text, raw_number


def _strip_comment(text: str) -> str:
    """Remove ``# comentário`` fora de strings."""
    quote = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'" and (i == 0 or text[i - 1] in " \t[{,:-"):
            quote = ch
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
        i += 1
    return text.rstrip()


def _unquote_double(body: str) -> str:
    out: list[str] = []
    i = 0
    escapes = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", '"': '"', "\\": "\\", "/": "/", " ": " "}
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in "xuU":
                width = {"x": 2, "u": 4, "U": 8}[nxt]
                digits = body[i + 2 : i + 2 + width]
                try:
                    out.append(chr(int(digits, 16)))
                    i += 2 + width
                    continue
                except ValueError:
                    pass
            out.append(escapes.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _scalar(text: str) -> Any:
    text = text.strip()
    if not text:
        return None
    if text[0] == '"' and text.endswith('"') and len(text) >= 2:
        return _unquote_double(text[1:-1])
    if text[0] == "'" and text.endswith("'") and len(text) >= 2:
        return text[1:-1].replace("''", "'")
    low = text.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low in ("null", "~"):
        return None
    if _NUMBER.match(text):
        return float(text) if "." in text else int(text)
    return text


def _split_flow(body: str) -> list[str]:
    """Divide o miolo de ``[...]``/``{...}`` em itens, respeitando aspas e aninhamento."""
    items: list[str] = []
    depth, quote, start, i = 0, "", 0, 0
    while i < len(body):
        ch = body[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            items.append(body[start:i])
            start = i + 1
        i += 1
    tail = body[start:]
    if tail.strip():
        items.append(tail)
    return items


def _flow(text: str, depth: int = 0) -> Any:
    text = text.strip()
    if depth > MAX_DEPTH:
        raise ValueError("YAML aninhado demais")
    if text.startswith("[") and text.endswith("]"):
        return [_flow(item, depth + 1) for item in _split_flow(text[1:-1])]
    if text.startswith("{") and text.endswith("}"):
        result: dict[str, Any] = {}
        for item in _split_flow(text[1:-1]):
            m = _KEY.match(item.strip())
            if not m:
                raise ValueError(f"item de mapa inválido: {item!r}")
            result[_scalar(m.group("key")) if m.group("key")[0] in "\"'" else m.group("key").strip()] = _flow(
                m.group("rest"), depth + 1
            )
        return result
    return _scalar(text)


class _Parser:
    def __init__(self, text: str) -> None:
        self.lines: list[_Line] = []
        self.raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.pos = 0
        for number, raw in enumerate(self.raw, 1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("%") or stripped == "---":
                continue
            self.lines.append(_Line(len(raw) - len(raw.lstrip(" ")), raw.strip(), number))

    def peek(self) -> _Line | None:
        return self.lines[self.pos] if self.pos < len(self.lines) else None

    def parse(self) -> Any:
        first = self.peek()
        if first is None:
            return None
        return self.block(first.indent, 0)

    def block(self, indent: int, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise ValueError("YAML aninhado demais")
        line = self.peek()
        if line is None:
            return None
        if line.text == "-" or line.text.startswith("- "):
            return self.sequence(line.indent, depth)
        return self.mapping(line.indent, depth)

    def sequence(self, indent: int, depth: int) -> list[Any]:
        items: list[Any] = []
        while (line := self.peek()) is not None and line.indent == indent and (
            line.text == "-" or line.text.startswith("- ")
        ):
            rest = _strip_comment(line.text[1:].strip())
            self.pos += 1
            if not rest:
                nxt = self.peek()
                items.append(self.block(nxt.indent, depth + 1) if nxt and nxt.indent > indent else None)
            elif _KEY.match(rest):
                # Mapa que começa na própria linha do hífen: ``- match: x``.
                inner_indent = indent + 2 + (len(line.text[1:]) - len(line.text[1:].lstrip()) - 1)
                self.lines.insert(self.pos, _Line(inner_indent, rest, line.raw_number))
                items.append(self.mapping(inner_indent, depth + 1))
            else:
                items.append(self.value(rest, indent, depth + 1))
        return items

    def mapping(self, indent: int, depth: int) -> dict[str, Any]:
        result: dict[str, Any] = {}
        while (line := self.peek()) is not None and line.indent == indent:
            m = _KEY.match(_strip_comment(line.text)) or _KEY.match(line.text)
            if not m or line.text.startswith("- "):
                raise ValueError(f"linha {line.raw_number}: esperado 'chave: valor'")
            raw_key = m.group("key")
            key = _scalar(raw_key) if raw_key[0] in "\"'" else raw_key.strip()
            self.pos += 1
            rest = _strip_comment(m.group("rest"))
            if not rest:
                nxt = self.peek()
                if nxt is not None and (
                    nxt.indent > indent or (nxt.indent == indent and (nxt.text == "-" or nxt.text.startswith("- ")))
                ):
                    result[str(key)] = self.block(nxt.indent, depth + 1)
                else:
                    result[str(key)] = None
            else:
                result[str(key)] = self.value(rest, indent, depth + 1)
        return result

    def value(self, rest: str, indent: int, depth: int) -> Any:
        if rest[0] in "|>" and re.fullmatch(r"[|>][+-]?\d*", rest):
            return self.block_scalar(rest, indent)
        if rest[0] in "[{":
            while not self._balanced(rest):
                nxt = self.peek()
                if nxt is None:
                    raise ValueError("lista ou mapa em linha não foi fechado")
                self.pos += 1
                rest += " " + _strip_comment(nxt.text)
            return _flow(rest, depth)
        if rest[0] in "\"'":
            quote = rest[0]
            while not self._quote_closed(rest, quote):
                nxt = self.peek()
                if nxt is None:
                    break
                self.pos += 1
                rest += " " + nxt.text
            return _scalar(rest)
        return _scalar(rest)

    @staticmethod
    def _balanced(text: str) -> bool:
        depth, quote, i = 0, "", 0
        while i < len(text):
            ch = text[i]
            if quote:
                if ch == "\\" and quote == '"':
                    i += 1
                elif ch == quote:
                    quote = ""
            elif ch in "\"'":
                quote = ch
            elif ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            i += 1
        return depth <= 0

    @staticmethod
    def _quote_closed(text: str, quote: str) -> bool:
        i = 1
        while i < len(text):
            if text[i] == "\\" and quote == '"':
                i += 2
                continue
            if text[i] == quote:
                if quote == "'" and text[i + 1 : i + 2] == "'":
                    i += 2
                    continue
                return True
            i += 1
        return False

    def block_scalar(self, header: str, parent_indent: int) -> str:
        """Texto de ``|`` e ``>``: as linhas seguintes, mais indentadas que a chave."""
        # ``self.lines`` perdeu linhas em branco e comentários; relê do texto original.
        current = self.lines[self.pos - 1].raw_number if self.pos else 0
        collected: list[str] = []
        block_indent: int | None = None
        consumed_until = current
        for number in range(current, len(self.raw)):
            raw = self.raw[number]
            if not raw.strip():
                collected.append("")
                consumed_until = number + 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            if indent < block_indent:
                break
            collected.append(raw[block_indent:])
            consumed_until = number + 1
        while collected and not collected[-1]:
            collected.pop()
        while self.pos < len(self.lines) and self.lines[self.pos].raw_number <= consumed_until:
            self.pos += 1
        folded = header.startswith(">")
        text = " ".join(collected) if folded else "\n".join(collected)
        return text if header.endswith("-") else text + "\n"


def loads(text: str) -> Any:
    return _Parser(text).parse()
