"""Catálogos de extensões consultados sob demanda (Open VSX, JetBrains, Pulsar, MELPA, GitHub)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..net import Net


@dataclass
class Listing:
    source: str
    key: str  # identificador dentro do catálogo
    title: str
    version: str = ""
    description: str = ""
    author: str = ""
    downloads: int = 0
    page: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class Source:
    """Um catálogo. ``hosts`` é tudo o que ele pode contatar, redirecionamentos inclusos."""

    id = ""
    label = ""
    formats = ""  # o que se espera encontrar
    hosts: tuple[str, ...] = ()
    base = ""

    def __init__(self, net: Net | None = None, base: str | None = None) -> None:
        self.net = net or Net(self.hosts)
        if base:
            self.base = base.rstrip("/")

    def search(self, query: str, limit: int = 20) -> list[Listing]:
        raise NotImplementedError

    def download(self, item: Listing) -> Path:
        raise NotImplementedError


def search_many(
    sources: list[Source], query: str, limit: int, on_done: Callable[[Source, list[Listing] | None, Exception | None], None]
) -> list[threading.Thread]:
    """Consulta os catálogos em paralelo; ``on_done`` roda em thread de apoio, uma vez por catálogo."""

    def run(src: Source) -> None:
        try:
            result, error = src.search(query, limit), None
        except Exception as exc:  # cada catálogo falha sozinho; o erro vai para a interface
            result, error = None, exc
        on_done(src, result, error)

    threads = [threading.Thread(target=run, args=(s,), daemon=True, name=f"market-{s.id}") for s in sources]
    for t in threads:
        t.start()
    return threads
