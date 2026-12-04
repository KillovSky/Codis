"""Estruturas de dados da camada de compatibilidade (sem Tkinter)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ThemeSpec:
    """Tema já traduzido: ``fields`` usa os nomes dos campos de ``src.theme.base.Theme``."""

    id: str
    name: str
    dark: bool
    fields: dict[str, str]


@dataclass
class SnippetSpec:
    lang: str
    prefix: str
    body: str
    description: str = ""


@dataclass
class LanguageSpec:
    """Linguagem traduzida; ``patterns`` é a lista ``(tag, regex)`` do realce de sintaxe."""

    id: str
    label: str
    extensions: list[str] = field(default_factory=list)
    comment: str | None = None
    comment_block: tuple[str, str] | None = None
    bracket_pairs: list[tuple[str, str]] = field(default_factory=list)
    patterns: list[tuple[str, str]] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)


@dataclass
class CodeCommand:
    """Comando que a extensão anuncia para a paleta (``id`` é o nome que o código registra)."""

    id: str
    title: str
    category: str = ""
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class CodeInfo:
    """O que dá para executar numa extensão, se o usuário permitir: runtime externo e comandos."""

    runtime: str  # "node" ou "python"
    entry: str  # arquivo de entrada (Node) ou pasta do pacote (Python), relativo à extensão
    commands: list[CodeCommand] = field(default_factory=list)


@dataclass
class Extension:
    """Uma extensão importada. ``kind`` é o formato de origem (veja ``registry``)."""

    id: str
    name: str
    version: str
    kind: str
    path: Path
    publisher: str = ""
    description: str = ""
    themes: list[ThemeSpec] = field(default_factory=list)
    snippets: list[SnippetSpec] = field(default_factory=list)
    languages: list[LanguageSpec] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    code: CodeInfo | None = None

    @property
    def empty(self) -> bool:
        return not (self.themes or self.snippets or self.languages or self.code)

    def counts(self) -> dict[str, int]:
        return {
            "themes": len(self.themes),
            "snippets": len(self.snippets),
            "languages": len(self.languages),
        }
