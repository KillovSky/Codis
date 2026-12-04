"""Leitores de extensões de outros editores. Importar o pacote registra todos os formatos."""

from __future__ import annotations

from . import (  # noqa: F401 - cada módulo se registra ao ser importado
    base16,
    brackets,
    eclipse,
    emacs,
    geany,
    generic,
    gtksource,
    helix,
    jetbrains,
    kate,
    micro,
    nano,
    notepadpp,
    pulsar,
    pyides,
    sublime,
)
