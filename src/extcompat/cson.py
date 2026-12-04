"""Leitor de um subconjunto de CSON (o JSON de CoffeeScript), o formato de gramáticas, snippets e
configurações dos pacotes do Atom e do Pulsar.

Aceita objetos por indentação ou entre chaves, listas, strings simples, duplas e de três aspas,
números, ``true``/``false``/``yes``/``no``/``null`` e comentários ``#``. Não avalia nada:
interpolação (``#{...}``), funções e regex literais não existem aqui. O que não for reconhecido
levanta ``ValueError``.
"""

from __future__ import annotations

import re
from typing import Any

MAX_DEPTH = 40
_BARE_KEY = re.compile(r"[A-Za-z_$][\w$.\-]*")
_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}
_WORDS = {"true": True, "yes": True, "on": True, "false": False, "no": False, "off": False, "null": None}


class _Reader:
    def __init__(self, text: str) -> None:
        self.s = text.replace("\r\n", "\n").replace("\r", "\n")
        self.i = 0
        self.n = len(self.s)

    # --- utilidades -----------------------------------------------------------------------

    def error(self, msg: str) -> ValueError:
        line = self.s.count("\n", 0, self.i) + 1
        return ValueError(f"CSON, linha {line}: {msg}")

    def skip_inline(self) -> None:
        while self.i < self.n and self.s[self.i] in " \t":
            self.i += 1

    def skip_comment(self) -> bool:
        if self.s.startswith("###", self.i):
            end = self.s.find("###", self.i + 3)
            self.i = self.n if end == -1 else end + 3
            return True
        if self.i < self.n and self.s[self.i] == "#":
            while self.i < self.n and self.s[self.i] != "\n":
                self.i += 1
            return True
        return False

    def skip_blank(self) -> None:
        """Pula espaços, quebras de linha e comentários."""
        while self.i < self.n:
            ch = self.s[self.i]
            if ch in " \t\n":
                self.i += 1
            elif not self.skip_comment():
                break

    def line_indent(self) -> int:
        start = self.s.rfind("\n", 0, self.i) + 1
        return self.i - start

    # --- valores --------------------------------------------------------------------------

    def parse(self) -> Any:
        self.skip_blank()
        if self.i >= self.n:
            return None
        if self.s[self.i] in "[{" or self._starts_value():
            value = self.value(0)
            self.skip_blank()
            if self.i < self.n:
                raise self.error("texto depois do valor")
            return value
        value = self.implicit_object(self.line_indent(), 0)
        self.skip_blank()
        if self.i < self.n:
            raise self.error("texto inesperado")
        return value

    def _starts_value(self) -> bool:
        """Verdadeiro se o texto atual é um valor solto, e não o início de ``chave: valor``."""
        save = self.i
        try:
            if self.s[self.i] in "'\"":
                self.string()
                self.skip_inline()
                return not (self.i < self.n and self.s[self.i] == ":")
            return False
        except ValueError:
            return False
        finally:
            self.i = save

    def value(self, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise self.error("aninhamento demais")
        self.skip_inline()
        if self.i >= self.n:
            raise self.error("valor esperado")
        ch = self.s[self.i]
        if ch == "[":
            return self.array(depth)
        if ch == "{":
            return self.braces(depth)
        if ch in "'\"":
            return self.string()
        m = _NUMBER.match(self.s, self.i)
        if m and (m.end() >= self.n or self.s[m.end()] in " \t\n,]}#"):
            self.i = m.end()
            text = m.group(0)
            return float(text) if re.search(r"[.eE]", text) else int(text)
        m = _BARE_KEY.match(self.s, self.i)
        if m and m.group(0).lower() in _WORDS:
            self.i = m.end()
            return _WORDS[m.group(0).lower()]
        raise self.error(f"valor não reconhecido: {self.s[self.i : self.i + 20]!r}")

    def string(self) -> str:
        quote = self.s[self.i]
        triple = quote * 3
        if self.s.startswith(triple, self.i):
            end = self.s.find(triple, self.i + 3)
            if end == -1:
                raise self.error("string de três aspas sem fim")
            raw = self.s[self.i + 3 : end]
            self.i = end + 3
            return self._dedent(raw)
        j = self.i + 1
        out: list[str] = []
        while j < self.n:
            ch = self.s[j]
            if ch == "\\" and j + 1 < self.n:
                nxt = self.s[j + 1]
                width = {"x": 2, "u": 4}.get(nxt)
                if width and re.fullmatch(r"[0-9a-fA-F]+", self.s[j + 2 : j + 2 + width] or "-"):
                    out.append(chr(int(self.s[j + 2 : j + 2 + width], 16)))
                    j += 2 + width
                    continue
                out.append(_ESCAPES.get(nxt, nxt))
                j += 2
            elif ch == quote:
                self.i = j + 1
                return "".join(out)
            elif ch == "\n":
                out.append(" ")  # CoffeeScript junta linhas de uma string simples com espaço
                j += 1
                while j < self.n and self.s[j] in " \t":
                    j += 1
            else:
                out.append(ch)
                j += 1
        raise self.error("string sem fim")

    @staticmethod
    def _dedent(raw: str) -> str:
        lines = raw.split("\n")
        if lines and not lines[0].strip():
            lines = lines[1:]
        if lines and not lines[-1].strip():
            lines = lines[:-1]
        indents = [len(x) - len(x.lstrip(" \t")) for x in lines if x.strip()]
        cut = min(indents) if indents else 0
        return "\n".join(x[cut:] for x in lines)

    def array(self, depth: int) -> list[Any]:
        self.i += 1
        items: list[Any] = []
        while True:
            self.skip_blank()
            if self.i >= self.n:
                raise self.error("lista sem fim")
            if self.s[self.i] == "]":
                self.i += 1
                return items
            if self.s[self.i] == ",":
                self.i += 1
                continue
            if self.s[self.i] == "{":
                items.append(self.braces(depth + 1))
            elif self._looks_like_pair():
                items.append(self.implicit_object(self.line_indent(), depth + 1, stop="]"))
            else:
                items.append(self.value(depth + 1))

    def _looks_like_pair(self) -> bool:
        save = self.i
        try:
            self.key()
            self.skip_inline()
            return self.i < self.n and self.s[self.i] == ":"
        except ValueError:
            return False
        finally:
            self.i = save

    def key(self) -> str:
        if self.s[self.i] in "'\"":
            return self.string()
        m = _BARE_KEY.match(self.s, self.i)
        if not m:
            raise self.error("chave esperada")
        self.i = m.end()
        return m.group(0)

    def braces(self, depth: int) -> dict[str, Any]:
        self.i += 1
        result: dict[str, Any] = {}
        while True:
            self.skip_blank()
            if self.i >= self.n:
                raise self.error("objeto sem fim")
            ch = self.s[self.i]
            if ch == "}":
                self.i += 1
                return result
            if ch == ",":
                self.i += 1
                continue
            self.pair(result, depth, self.line_indent())

    def pair(self, into: dict[str, Any], depth: int, indent: int) -> bool:
        """Lê ``chave: valor`` e diz se o valor estava na mesma linha."""
        key = self.key()
        self.skip_inline()
        if self.i >= self.n or self.s[self.i] != ":":
            raise self.error(f"':' esperado depois de {key!r}")
        self.i += 1
        self.skip_inline()
        # Valor na mesma linha, ou bloco indentado na seguinte.
        if self.i < self.n and self.s[self.i] not in "\n#":
            into[key] = self.value(depth + 1)
            return True
        self.skip_blank()
        if self.i >= self.n or self.line_indent() <= indent:
            into[key] = None
            return False
        into[key] = self.block_value(depth + 1)
        return False

    def block_value(self, depth: int) -> Any:
        if self.s[self.i] in "[{" or self._starts_value():
            return self.value(depth)
        return self.implicit_object(self.line_indent(), depth)

    def implicit_object(self, indent: int, depth: int, stop: str = "") -> dict[str, Any]:
        if depth > MAX_DEPTH:
            raise self.error("aninhamento demais")
        result: dict[str, Any] = {}
        while True:
            self.skip_blank()
            if self.i >= self.n or (stop and self.s[self.i] == stop):
                return result
            if self.s[self.i] == ",":
                return result
            col = self.line_indent()
            if col < indent:
                return result
            if col > indent:
                raise self.error("indentação inesperada")
            if self.pair(result, depth, indent):
                # Mais de uma chave na mesma linha só é válido entre chaves; aqui a linha termina.
                self.skip_inline()
                self.skip_comment()
                if self.i < self.n and self.s[self.i] not in "\n]},":
                    raise self.error("texto depois do valor")


def loads(text: str) -> Any:
    return _Reader(text.lstrip("\ufeff")).parse()
