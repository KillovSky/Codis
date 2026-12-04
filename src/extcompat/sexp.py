"""Leitor de expressões simbólicas do Emacs Lisp (só lê; nada é avaliado).

Devolve listas, strings, números e ``Sym`` (símbolos). ``'x`` vira ``[Sym("quote"), x]``, a crase
e a vírgula viram ``Sym("`")`` e ``Sym(",")``/``Sym(",@")``, e o par pontuado ``(a . b)`` mantém o
ponto como ``Sym(".")``.
"""

from __future__ import annotations

from typing import Any

MAX_DEPTH = 120
_DELIMS = set("()[]\"';` \t\r\n,")


class Sym(str):
    """Símbolo; é uma ``str``, mas se distingue de uma string do código-fonte."""

    __slots__ = ()

    def __repr__(self) -> str:
        return f"Sym({str.__repr__(self)})"


QUOTE, BACKQUOTE, COMMA, COMMA_AT, DOT = Sym("quote"), Sym("`"), Sym(","), Sym(",@"), Sym(".")


class _Reader:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0
        self.n = len(text)

    def skip(self) -> None:
        while self.i < self.n:
            ch = self.s[self.i]
            if ch in " \t\r\n\f":
                self.i += 1
            elif ch == ";":
                while self.i < self.n and self.s[self.i] != "\n":
                    self.i += 1
            else:
                break

    def forms(self) -> list[Any]:
        out: list[Any] = []
        while True:
            self.skip()
            if self.i >= self.n:
                return out
            if self.s[self.i] in ")]":
                self.i += 1  # fecha-parêntese sobrando: ignora e segue
                continue
            out.append(self.form(0))

    def form(self, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise ValueError("Lisp aninhado demais")
        self.skip()
        if self.i >= self.n:
            raise ValueError("fim inesperado do arquivo")
        ch = self.s[self.i]
        if ch in "([":
            return self.seq(")" if ch == "(" else "]", depth)
        if ch == "'":
            self.i += 1
            return [QUOTE, self.form(depth + 1)]
        if ch == "`":
            self.i += 1
            return [BACKQUOTE, self.form(depth + 1)]
        if ch == ",":
            self.i += 1
            op = COMMA
            if self.i < self.n and self.s[self.i] == "@":
                self.i += 1
                op = COMMA_AT
            return [op, self.form(depth + 1)]
        if ch == '"':
            return self.string()
        if ch == "#" and self.s.startswith("#'", self.i):
            self.i += 2
            return [Sym("function"), self.form(depth + 1)]
        if ch == "?":
            return self.char()
        return self.atom()

    def seq(self, close: str, depth: int) -> list[Any]:
        self.i += 1
        items: list[Any] = []
        while True:
            self.skip()
            if self.i >= self.n:
                return items  # lista não fechada: devolve o que leu
            if self.s[self.i] in ")]":
                self.i += 1
                return items
            items.append(self.form(depth + 1))

    def string(self) -> str:
        j = self.i + 1
        out: list[str] = []
        while j < self.n:
            ch = self.s[j]
            if ch == "\\" and j + 1 < self.n:
                nxt = self.s[j + 1]
                if nxt == "\n":
                    j += 2
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "e": "\x1b"}.get(nxt, nxt))
                j += 2
            elif ch == '"':
                self.i = j + 1
                return "".join(out)
            else:
                out.append(ch)
                j += 1
        self.i = self.n
        raise ValueError("string sem fim")

    def char(self) -> Sym:
        """Literal de caractere (``?a``, ``?\\(``): vira um símbolo opaco."""
        j = self.i + 1
        if j < self.n and self.s[j] == "\\":
            j += 2
        else:
            j += 1
        text = self.s[self.i : j]
        self.i = j
        return Sym(text)

    def atom(self) -> Any:
        j = self.i
        while j < self.n and self.s[j] not in _DELIMS:
            if self.s[j] == "\\" and j + 1 < self.n:
                j += 1
            j += 1
        if j == self.i:
            j += 1  # caractere solto inesperado
        text = self.s[self.i : j]
        self.i = j
        try:
            return int(text)
        except ValueError:
            pass
        try:
            return float(text)
        except ValueError:
            return Sym(text)


def parse_all(text: str) -> list[Any]:
    return _Reader(text).forms()


def walk(node: Any):
    """Percorre todas as listas do código, de fora para dentro."""
    if isinstance(node, list):
        yield node
        for item in node:
            yield from walk(item)


def head(node: Any) -> str:
    """Nome do primeiro elemento de uma lista (``''`` se não houver)."""
    if isinstance(node, list) and node and isinstance(node[0], Sym):
        return str(node[0])
    return ""


def unquote(node: Any) -> Any:
    """Remove ``'`` e a crase da frente de um valor."""
    while isinstance(node, list) and len(node) == 2 and node[0] in (QUOTE, BACKQUOTE):
        node = node[1]
    return node


def plist(items: list[Any]) -> dict[str, Any]:
    """Lista de propriedades ``(:chave valor ...)`` como dicionário."""
    out: dict[str, Any] = {}
    i = 0
    while i < len(items) - 1:
        if isinstance(items[i], Sym) and items[i].startswith(":"):
            out[str(items[i])] = items[i + 1]
            i += 2
        else:
            i += 1
    return out
